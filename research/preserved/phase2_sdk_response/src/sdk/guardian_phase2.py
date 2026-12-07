"""Guardian SDK entry point for Q-Guardian.

Provides the main Guardian class that serves as the facade
for the entire framework. Users interact with this class
to manage plugins, events, hooks, and adapters.
"""

from __future__ import annotations

import inspect
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, cast

import structlog

from q_guardian.config.settings import is_production_environment
from q_guardian.core.framework_state import FrameworkState, FrameworkStateMachine
from q_guardian.events.bus import EventBus
from q_guardian.framework.config import FrameworkConfig
from q_guardian.framework.context import FrameworkContext
from q_guardian.hooks.manager import HookManager
from q_guardian.plugins.registry import PluginRegistry
from q_guardian.runtime.context import RuntimeContext
from q_guardian.runtime.managers import (
    MemoryTracker,
    RequestManager,
    SessionManager,
    ToolExecutionTracker,
)
from q_guardian.sdk.auth import authorize, deny_anonymous
from q_guardian.sdk.handles import GuardedHandle
from q_guardian.utils.uuid_utils import generate_uuid

if TYPE_CHECKING:
    from collections.abc import Callable

    from q_guardian.adapters.base import Adapter
    from q_guardian.events.base import Event, EventHandler
    from q_guardian.plugins.base import Plugin, PluginMetadata
    from q_guardian.runtime.models import Agent, AgentSession
    from q_guardian.sdk.auth import SDKAuthenticator, SDKIdentity

logger = structlog.get_logger("sdk.guardian")


@dataclass
class PluginError:
    """Error information from a failed plugin execution."""

    plugin_name: str
    interface: str
    error_type: str
    message: str
    timestamp: str = field(
        default_factory=lambda: __import__("datetime").datetime.now().isoformat()
    )


@dataclass
class PluginResult:
    """Result from a plugin execution, including potential error information.

    Supports dict-like access for backward compatibility.
    """

    plugin_name: str
    interface: str
    success: bool
    data: Any = None
    error: PluginError | None = None

    @property
    def is_error(self) -> bool:
        return not self.success or self.error is not None

    def __getitem__(self, key: str) -> Any:
        """Support dict-like access for backward compatibility."""
        if self.error is not None:
            raise KeyError(key)
        if self.data is None:
            raise KeyError(key)
        return self.data[key]

    def get(self, key: str, default: Any = None) -> Any:
        """Support dict-like get for backward compatibility."""
        if self.error is not None:
            return default
        if self.data is None:
            return default
        return self.data.get(key, default)

    def __contains__(self, key: str) -> bool:
        """Support 'in' operator for backward compatibility."""
        if self.error is not None:
            return False
        if self.data is None:
            return False
        return key in self.data


class Guardian:
    """Main entry point for the Q-Guardian security framework.

    The Guardian class is a Facade that provides a clean public API
    for managing the framework lifecycle, plugins, events, hooks,
    and adapters.

    Example::

        from q_guardian import Guardian

        guardian = Guardian()
        await guardian.start()
        # ... framework is running ...
        await guardian.shutdown()

    Example with plugins::

        guardian = Guardian()
        await guardian.start()
        guardian.register_plugin(MySecurityPlugin())
        await guardian.shutdown()
    """

    def __init__(
        self,
        config: FrameworkConfig | None = None,
        *,
        authenticator: SDKAuthenticator | None = None,
    ) -> None:
        """Initialize the Guardian framework.

        Args:
            config: Optional framework configuration. If None,
                    default configuration is used.
            authenticator: Optional SDK credential. When given, every
                    dispatch call re-verifies it and raises
                    ``AuthenticationError`` on failure. When omitted the
                    SDK is unauthenticated, as before.
        """
        self._authenticator = authenticator
        self._identity: SDKIdentity | None = None
        self._config = config or FrameworkConfig()
        self._state_machine = FrameworkStateMachine()
        self._event_bus = EventBus()
        self._plugin_registry = PluginRegistry()
        self._hook_manager = HookManager()
        self._adapters: dict[str, Adapter] = {}
        self._context: FrameworkContext | None = None

        # Runtime managers
        self._session_manager = SessionManager()
        self._request_manager = RequestManager()
        self._tool_tracker = ToolExecutionTracker()
        self._memory_tracker = MemoryTracker()

        # Current runtime state
        self._current_agent: Agent | None = None
        self._current_session: AgentSession | None = None
        self._runtime_context: RuntimeContext | None = None

    @property
    def identity(self) -> SDKIdentity | None:
        """The caller verified by the most recent authenticated call."""
        return self._identity

    async def _guard(self, operation: str) -> None:
        """Authenticate (re-verify the credential), then authorize ``operation``.

        Runs before the operation body, so a denied call has no side effects.
        The decision uses the identity just verified, not shared state.
        """
        if self._authenticator is None:
            if is_production_environment():
                deny_anonymous(operation)
            return
        self._identity = None
        identity = await self._authenticator.authenticate(operation)
        self._identity = identity
        authorize(identity, operation)

    def _guard_sync(self, operation: str) -> None:
        """Authenticate and authorize a synchronous operation.

        API keys are re-verified on every call (a synchronous lookup), so
        revocation and expiry apply immediately. A bearer token cannot be
        re-checked synchronously (the revocation store is async), so its sync
        calls are denied (``sync_verification_unsupported``) instead of trusting
        a cached identity; use the async operations with bearer credentials.
        """
        if self._authenticator is None:
            if is_production_environment():
                deny_anonymous(operation)
            return
        self._identity = None
        identity = self._authenticator.authenticate_sync(operation)
        self._identity = identity
        authorize(identity, operation)

    def _handle(self, operation: str, target: object) -> object:
        """Return ``target`` as is for an unsecured Guardian, else a guarded handle."""
        if self._authenticator is None:
            return target
        return GuardedHandle(target, lambda: self._guard_sync(operation), operation)

    @property
    def state(self) -> FrameworkState:
        """Return the current framework state."""
        return self._state_machine.state

    @property
    def events(self) -> EventBus:
        """Access the event bus directly."""
        self._guard_sync("events")
        return cast("EventBus", self._handle("events", self._event_bus))

    @property
    def plugins(self) -> PluginRegistry:
        """Access the plugin registry directly."""
        self._guard_sync("plugins")
        return cast("PluginRegistry", self._handle("plugins", self._plugin_registry))

    @property
    def config(self) -> FrameworkConfig:
        """Access the framework configuration."""
        self._guard_sync("config")
        return self._config

    @property
    def runtime(self) -> RuntimeContext | None:
        """Access the current runtime context.

        Returns:
            The RuntimeContext if the framework is running, None otherwise.
        """
        self._guard_sync("runtime")
        return self._runtime_context

    @property
    def current_agent(self) -> Agent | None:
        """Return the currently active agent."""
        self._guard_sync("current_agent")
        return self._current_agent

    @property
    def current_session(self) -> AgentSession | None:
        """Return the currently active session."""
        self._guard_sync("current_session")
        return self._current_session

    @property
    def session_manager(self) -> SessionManager:
        """Access the session manager directly."""
        self._guard_sync("session_manager")
        return cast("SessionManager", self._handle("session_manager", self._session_manager))

    @property
    def request_manager(self) -> RequestManager:
        """Access the request manager directly."""
        self._guard_sync("request_manager")
        return cast("RequestManager", self._handle("request_manager", self._request_manager))

    @property
    def tool_tracker(self) -> ToolExecutionTracker:
        """Access the tool execution tracker directly."""
        self._guard_sync("tool_tracker")
        return cast("ToolExecutionTracker", self._handle("tool_tracker", self._tool_tracker))

    @property
    def memory_tracker(self) -> MemoryTracker:
        """Access the memory tracker directly."""
        self._guard_sync("memory_tracker")
        return cast("MemoryTracker", self._handle("memory_tracker", self._memory_tracker))

    def get_context(self) -> FrameworkContext | None:
        """Get the current framework context.

        Returns:
            The FrameworkContext, or None if the framework hasn't started.
        """
        self._guard_sync("get_context")
        return self._context

    async def start(self) -> None:
        """Start the Q-Guardian framework.

        Performs the full startup sequence:
        1. Transitions to INITIALIZING
        2. Creates the FrameworkContext
        3. Discovers plugins (if auto_discover is enabled)
        4. Initializes all plugins
        5. Starts all plugins
        6. Transitions to RUNNING
        7. Publishes FrameworkStarted event

        Raises:
            StateTransitionError: If the framework is not in a valid
                state for starting.
        """
        await self._guard("start")
        self._state_machine.transition_to(FrameworkState.INITIALIZING)

        self._context = FrameworkContext(
            logger=logger,
            config=self._config,
            event_bus=self._event_bus,
            plugin_registry=self._plugin_registry,
            hook_manager=self._hook_manager,
            session_id=generate_uuid(),
        )

        self._state_machine.transition_to(FrameworkState.STARTING)

        if self._config.plugins.enabled:
            self._discover_and_register_plugins()

        await self._plugin_registry.initialize_all(self._context)
        await self._plugin_registry.start_all()

        self._state_machine.transition_to(FrameworkState.RUNNING)

        self._update_runtime_context()

        from q_guardian.events.standard import FrameworkStarted

        await self._event_bus.publish(
            FrameworkStarted(
                source="guardian",
                data={"session_id": self._context.session_id},
            )
        )

        logger.info(
            "guardian_started",
            session_id=self._context.session_id,
            plugins=len(self._plugin_registry.list_plugins()),
        )

    async def shutdown(self) -> None:
        """Shut down the Q-Guardian framework.

        Performs the shutdown sequence:
        1. Transitions to STOPPING
        2. Publishes FrameworkStopped event
        3. Stops all plugins in reverse order
        4. Clears event bus
        5. Transitions to STOPPED

        If the framework is not running, this is a no-op.
        """
        await self._guard("shutdown")
        if self._state_machine.state not in (
            FrameworkState.RUNNING,
            FrameworkState.ERROR,
        ):
            return

        self._state_machine.transition_to(FrameworkState.STOPPING)

        from q_guardian.events.standard import FrameworkStopped

        await self._event_bus.publish(FrameworkStopped(source="guardian", data={}))

        await self._plugin_registry.stop_all()
        await self._event_bus.clear()
        await self._hook_manager.clear()

        self._state_machine.transition_to(FrameworkState.STOPPED)
        logger.info("guardian_shutdown")

    # ------------------------------------------------------------------
    # Plugin Management
    # ------------------------------------------------------------------

    def register_plugin(self, plugin: Plugin) -> None:
        """Register a plugin with the framework.

        Args:
            plugin: The plugin instance to register.
        """
        self._guard_sync("register_plugin")
        self._plugin_registry.register_plugin(plugin)

    def unregister_plugin(self, name: str) -> None:
        """Unregister a plugin by name.

        Args:
            name: The plugin name to remove.
        """
        self._guard_sync("unregister_plugin")
        self._plugin_registry.unregister_plugin(name)

    def enable_plugin(self, name: str) -> None:
        """Enable a registered plugin.

        Args:
            name: The plugin name.
        """
        self._guard_sync("enable_plugin")
        self._plugin_registry.enable_plugin(name)

    def disable_plugin(self, name: str) -> None:
        """Disable a registered plugin.

        Args:
            name: The plugin name.
        """
        self._guard_sync("disable_plugin")
        self._plugin_registry.disable_plugin(name)

    def list_plugins(self) -> list[PluginMetadata]:
        """List all registered plugins.

        Returns:
            List of plugin metadata objects.
        """
        self._guard_sync("list_plugins")
        return self._plugin_registry.list_plugins()

    def get_plugin(self, name: str) -> Plugin:
        """Get a plugin by name.

        Args:
            name: The plugin name.

        Returns:
            The plugin instance.

        Raises:
            KeyError: If the plugin is not registered.
        """
        self._guard_sync("get_plugin")
        plugin = self._plugin_registry.get_plugin(name)
        return cast("Plugin", self._handle("get_plugin", plugin))

    # ------------------------------------------------------------------
    # Event System
    # ------------------------------------------------------------------

    async def publish(self, event: Event) -> Event:
        """Publish an event to the event bus.

        Args:
            event: The event to publish.

        Returns:
            The published event after handler processing.
        """
        await self._guard("publish")
        return await self._event_bus.publish(event)

    async def subscribe(
        self,
        event_type: str,
        handler: EventHandler,
        priority: int = 0,
    ) -> int:
        """Subscribe a handler to an event type.

        Args:
            event_type: The event type to subscribe to.
            handler: The async handler callable.
            priority: Handler execution priority.

        Returns:
            Subscription ID for later unsubscribe.
        """
        await self._guard("subscribe")
        return await self._event_bus.subscribe(event_type, handler, priority)

    async def unsubscribe(self, subscription_id: int) -> bool:
        """Unsubscribe a handler.

        Args:
            subscription_id: The subscription ID from subscribe().

        Returns:
            True if the subscription was removed.
        """
        await self._guard("unsubscribe")
        return await self._event_bus.unsubscribe(subscription_id)

    # ------------------------------------------------------------------
    # Hook System
    # ------------------------------------------------------------------

    async def register_hook(
        self,
        hook_name: str,
        handler: Callable[..., Any],
    ) -> None:
        """Register a lifecycle hook handler.

        Args:
            hook_name: The hook point name.
            handler: The callable to execute at this hook point.
        """
        await self._guard("register_hook")
        await self._hook_manager.register_hook(hook_name, handler)

    async def execute_hook(self, hook_name: str, **kwargs: Any) -> dict[str, Any]:
        """Execute all handlers for a named hook.

        Args:
            hook_name: The hook point name.
            **kwargs: Arguments passed to handlers.

        Returns:
            The merged context dictionary.
        """
        await self._guard("execute_hook")
        return await self._hook_manager.execute_hook(hook_name, **kwargs)

    # ------------------------------------------------------------------
    # Adapter Management
    # ------------------------------------------------------------------

    def register_adapter(self, adapter: Adapter) -> None:
        """Register an AI framework adapter.

        Args:
            adapter: The adapter instance.
        """
        self._guard_sync("register_adapter")
        self._adapters[adapter.name] = adapter
        logger.info("adapter_registered", adapter_name=adapter.name)

    def get_adapter(self, name: str) -> Adapter:
        """Get an adapter by name.

        Args:
            name: The adapter name.

        Returns:
            The adapter instance.

        Raises:
            KeyError: If the adapter is not registered.
        """
        self._guard_sync("get_adapter")
        if name not in self._adapters:
            msg = f"Adapter '{name}' is not registered"
            raise KeyError(msg)
        return cast("Adapter", self._handle("get_adapter", self._adapters[name]))

    # ------------------------------------------------------------------
    # Convenience Methods (Plugin Dispatch)
    # ------------------------------------------------------------------

    async def scan_prompt(self, prompt: str, **kwargs: Any) -> dict[str, PluginResult]:
        """Scan a prompt through registered prompt scanners.

        Executes the 'before_prompt' hook, dispatches to plugins
        implementing 'prompt_scanner', executes 'after_prompt' hook,
        and publishes events.

        Args:
            prompt: The prompt text to scan.
            **kwargs: Additional context for scanning.

        Returns:
            Aggregated scan results from all scanners, including any errors.
        """
        await self._guard("scan_prompt")
        from q_guardian.events.standard import AfterPrompt, BeforePrompt

        await self._hook_manager.execute_hook("before_prompt", prompt=prompt, **kwargs)

        await self._event_bus.publish(
            BeforePrompt(
                source="guardian",
                data={"prompt": prompt, **kwargs},
            )
        )

        scanners = self._plugin_registry.get_plugins_by_interface("prompt_scanner")
        results: dict[str, PluginResult] = {}
        for scanner in scanners:
            if hasattr(scanner, "scan_prompt"):
                try:
                    result = await scanner.scan_prompt(prompt, **kwargs)
                    results[scanner.name] = PluginResult(
                        plugin_name=scanner.name,
                        interface="prompt_scanner",
                        success=True,
                        data=result,
                    )
                except Exception as exc:
                    logger.error(
                        "scanner_error",
                        plugin=scanner.name,
                        exc_info=True,
                    )
                    results[scanner.name] = PluginResult(
                        plugin_name=scanner.name,
                        interface="prompt_scanner",
                        success=False,
                        error=PluginError(
                            plugin_name=scanner.name,
                            interface="prompt_scanner",
                            error_type=type(exc).__name__,
                            message=str(exc),
                        ),
                    )

        context = await self._hook_manager.execute_hook(
            "after_prompt", prompt=prompt, results=results, **kwargs
        )

        await self._event_bus.publish(
            AfterPrompt(
                source="guardian",
                data={"prompt": prompt, "results": results},
            )
        )

        return cast("dict[str, PluginResult]", context.get("results", results))

    async def monitor(self, event_data: dict[str, Any]) -> dict[str, PluginResult]:
        """Monitor runtime activity through registered monitors.

        Args:
            event_data: Runtime event data to monitor.

        Returns:
            Aggregated monitoring results, including any errors.
        """
        await self._guard("monitor")
        monitors = self._plugin_registry.get_plugins_by_interface("runtime_monitor")
        results: dict[str, PluginResult] = {}
        for monitor in monitors:
            if hasattr(monitor, "monitor"):
                try:
                    result = await monitor.monitor(event_data)
                    results[monitor.name] = PluginResult(
                        plugin_name=monitor.name,
                        interface="runtime_monitor",
                        success=True,
                        data=result,
                    )
                except Exception as exc:
                    logger.error(
                        "monitor_error",
                        plugin=monitor.name,
                        exc_info=True,
                    )
                    results[monitor.name] = PluginResult(
                        plugin_name=monitor.name,
                        interface="runtime_monitor",
                        success=False,
                        error=PluginError(
                            plugin_name=monitor.name,
                            interface="runtime_monitor",
                            error_type=type(exc).__name__,
                            message=str(exc),
                        ),
                    )
        return results

    async def calculate_risk(self, data: dict[str, Any]) -> dict[str, PluginResult]:
        """Calculate risk through registered risk engines.

        Args:
            data: Data to assess for risk.

        Returns:
            Aggregated risk assessment results, including any errors.
        """
        await self._guard("calculate_risk")
        engines = self._plugin_registry.get_plugins_by_interface("risk_engine")
        results: dict[str, PluginResult] = {}
        for engine in engines:
            if hasattr(engine, "calculate_risk"):
                try:
                    result = await engine.calculate_risk(data)
                    results[engine.name] = PluginResult(
                        plugin_name=engine.name,
                        interface="risk_engine",
                        success=True,
                        data=result,
                    )
                except Exception as exc:
                    logger.error(
                        "risk_calculation_error",
                        plugin=engine.name,
                        exc_info=True,
                    )
                    results[engine.name] = PluginResult(
                        plugin_name=engine.name,
                        interface="risk_engine",
                        success=False,
                        error=PluginError(
                            plugin_name=engine.name,
                            interface="risk_engine",
                            error_type=type(exc).__name__,
                            message=str(exc),
                        ),
                    )
        return results

    async def enforce_policy(self, data: dict[str, Any]) -> dict[str, PluginResult]:
        """Enforce policies through registered policy engines.

        Args:
            data: Data to check against policies.

        Returns:
            Aggregated policy enforcement results, including any errors.
        """
        await self._guard("enforce_policy")
        engines = self._plugin_registry.get_plugins_by_interface("policy_engine")
        results: dict[str, PluginResult] = {}
        for engine in engines:
            if hasattr(engine, "enforce_policy"):
                try:
                    # E7/Module D: hand the verified caller to engines that take an actor.
                    if "actor" in inspect.signature(engine.enforce_policy).parameters:
                        actor = self._identity.subject if self._identity else None
                        result = await engine.enforce_policy(data, actor=actor)
                    else:
                        result = await engine.enforce_policy(data)
                    results[engine.name] = PluginResult(
                        plugin_name=engine.name,
                        interface="policy_engine",
                        success=True,
                        data=result,
                    )
                except Exception as exc:
                    logger.error(
                        "policy_enforcement_error",
                        plugin=engine.name,
                        exc_info=True,
                    )
                    results[engine.name] = PluginResult(
                        plugin_name=engine.name,
                        interface="policy_engine",
                        success=False,
                        error=PluginError(
                            plugin_name=engine.name,
                            interface="policy_engine",
                            error_type=type(exc).__name__,
                            message=str(exc),
                        ),
                    )
        return results

    async def execute_response(self, data: dict[str, Any]) -> dict[str, PluginResult]:
        """Run registered ``response_engine`` plugins (E7). Inactive unless one is registered
        and its own config enables execution; a disabled plugin reports an error result."""
        await self._guard("execute_response")
        results: dict[str, PluginResult] = {}
        for engine in self._plugin_registry.get_plugins_by_interface("response_engine"):
            try:
                results[engine.name] = PluginResult(
                    plugin_name=engine.name,
                    interface="response_engine",
                    success=True,
                    data=await engine.respond(data),  # type: ignore[attr-defined]
                )
            except Exception as exc:
                logger.error(
                    "response_execution_error", plugin=engine.name, error_type=type(exc).__name__
                )
                results[engine.name] = PluginResult(
                    plugin_name=engine.name,
                    interface="response_engine",
                    success=False,
                    error=PluginError(
                        plugin_name=engine.name,
                        interface="response_engine",
                        error_type=type(exc).__name__,
                        message=str(exc),
                    ),
                )
        return results

    # ------------------------------------------------------------------
    # Runtime Management
    # ------------------------------------------------------------------

    async def create_session(
        self,
        agent_id: str = "",
        conversation_id: str = "",
        user_id: str = "",
        metadata: dict[str, Any] | None = None,
    ) -> AgentSession:
        """Create a new runtime session.

        Creates a session, links it to the current agent if set,
        and updates the runtime context.

        Args:
            agent_id: Agent that owns this session. If empty,
                      uses the current agent's ID.
            conversation_id: Optional conversation identifier.
            user_id: Optional end-user identifier.
            metadata: Optional session metadata.

        Returns:
            The newly created session.
        """
        await self._guard("create_session")
        if not agent_id and self._current_agent:
            agent_id = self._current_agent.id

        session = await self._session_manager.create_session(
            agent_id=agent_id,
            conversation_id=conversation_id,
            user_id=user_id,
            metadata=metadata,
        )
        self._current_session = session
        self._update_runtime_context()

        from q_guardian.runtime.events import SessionStarted

        await self._event_bus.publish(
            SessionStarted(
                source="guardian",
                data={"session_id": session.session_id, "agent_id": agent_id},
            )
        )
        return session

    async def close_session(self) -> bool:
        """Close the current runtime session.

        Returns:
            True if a session was closed, False if no session was active.
        """
        await self._guard("close_session")
        if self._current_session is None:
            return False

        session_id = self._current_session.session_id
        closed = await self._session_manager.close_session(session_id)

        if closed:
            from q_guardian.runtime.events import SessionEnded

            await self._event_bus.publish(
                SessionEnded(
                    source="guardian",
                    data={"session_id": session_id},
                )
            )

        self._current_session = None
        self._update_runtime_context()
        return closed

    def set_agent(self, agent: Agent) -> None:
        """Set the current active agent.

        Activates the agent and updates the runtime context.

        Args:
            agent: The agent to set as current.
        """
        self._guard_sync("set_agent")
        if self._current_agent and self._current_agent.id != agent.id:
            self._current_agent.deactivate()

        agent.activate()
        self._current_agent = agent
        self._update_runtime_context()

    def get_runtime_context(self) -> RuntimeContext | None:
        """Get the current runtime context.

        Returns:
            The RuntimeContext, or None if not initialized.
        """
        self._guard_sync("get_runtime_context")
        return self._runtime_context

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _update_runtime_context(self) -> None:
        """Update the runtime context with current state."""
        self._runtime_context = RuntimeContext(
            current_agent=self._current_agent,
            current_session=self._current_session,
            framework_context=self._context,
        )

    def _discover_and_register_plugins(self) -> None:
        """Discover and register plugins from entry points."""
        discovered = PluginRegistry.discover_plugins()
        for plugin in discovered:
            try:
                if not self._plugin_registry.has_plugin(plugin.name):
                    self._plugin_registry.register_plugin(plugin)
            except Exception:
                logger.warning(
                    "plugin_auto_registration_failed",
                    plugin_name=plugin.name,
                    exc_info=True,
                )

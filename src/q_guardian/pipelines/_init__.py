"""Minimal init for pipelines module - avoids namespace collisions.

Use direct module imports with sys.path.insert(0, 'src'):
    from q_guardian.pipelines.standard import StandardPipeline

Do not import from q_guardian.* inside this module to avoid circular deps.
"""

#!/usr/bin/env python3
"""
Convert archify JSON format to Mermaid diagrams.
Supports architecture and workflow diagram types.
"""

import json
import sys
from pathlib import Path
from typing import Any


def escape_mermaid(text: str) -> str:
    """Escape text for Mermaid node labels."""
    return text.replace('"', '\\"').replace('\n', '<br/>').replace('[', '&#91;').replace(']', '&#93;')


def mermaid_node_id(label: str) -> str:
    """Generate a valid Mermaid node ID from label."""
    return label.lower().replace(' ', '_').replace('-', '_').replace('.', '_').replace('/', '_').replace('(', '').replace(')', '').replace(':', '').replace(',', '').replace('&', 'and')


def convert_architecture_to_mermaid(data: dict) -> str:
    """Convert architecture diagram to Mermaid flowchart."""
    lines = ['flowchart TB']
    
    # Components
    components = data.get('components', [])
    comp_by_id = {c['id']: c for c in components}
    
    # Group by row for subgraphs (regions/boundaries)
    boundaries = data.get('boundaries', [])
    
    # Create nodes
    for comp in components:
        node_id = mermaid_node_id(comp['id'])
        label = comp.get('label', comp['id'])
        sublabel = comp.get('sublabel', '')
        full_label = f"{label}\\n{sublabel}" if sublabel else label
        escaped = escape_mermaid(full_label)
        
        # Determine shape based on type
        ctype = comp.get('type', 'backend')
        if ctype == 'external':
            lines.append(f'    {node_id}[("{escaped}")]')
        elif ctype == 'database':
            lines.append(f'    {node_id}[("{(escaped)}")]')
        elif ctype == 'backend':
            lines.append(f'    {node_id}["{escaped}"]')
        else:
            lines.append(f'    {node_id}["{escaped}"]')
    
    # Add boundary subgraphs
    for boundary in boundaries:
        btype = boundary.get('kind', 'region')
        label = boundary.get('label', '')
        wraps = boundary.get('wraps', [])
        if wraps:
            lines.append(f'    subgraph {mermaid_node_id(label)} ["{label}"]')
            lines.append('        direction TB')
            for wrap_id in wraps:
                if wrap_id in comp_by_id:
                    lines.append(f'        {mermaid_node_id(wrap_id)}')
            lines.append('    end')
    
    # Connections
    connections = data.get('connections', [])
    for conn in connections:
        from_id = mermaid_node_id(conn['from'])
        to_id = mermaid_node_id(conn['to'])
        label = conn.get('label', '')
        if label:
            lines.append(f'    {from_id} -->|{escape_mermaid(label)}| {to_id}')
        else:
            lines.append(f'    {from_id} --> {to_id}')
    
    return '\n'.join(lines)


def convert_workflow_to_mermaid(data: dict) -> str:
    """Convert workflow diagram to Mermaid flowchart with lanes."""
    lines = ['flowchart TB']
    
    lanes = data.get('lanes', [])
    nodes = data.get('nodes', [])
    edges = data.get('edges', [])
    groups = data.get('groups', [])
    
    # Build lane lookup
    lane_by_id = {lane['id']: lane for lane in lanes}
    node_by_id = {node['id']: node for node in nodes}
    
    # Create subgraphs for lanes
    for lane in lanes:
        lane_nodes = [n for n in nodes if n.get('lane') == lane['id']]
        if not lane_nodes:
            continue
        lines.append(f'    subgraph {mermaid_node_id(lane["id"])} ["{lane["label"]}"]')
        lines.append('        direction LR')
        for node in lane_nodes:
            node_id = mermaid_node_id(node['id'])
            label = node.get('label', node['id'])
            sublabel = node.get('sublabel', '')
            full_label = f"{label}\\n{sublabel}" if sublabel else label
            escaped = escape_mermaid(full_label)
            
            ntype = node.get('type', 'backend')
            if ntype == 'external':
                lines.append(f'        {node_id}[("{escaped}")]')
            elif ntype == 'database':
                lines.append(f'        {node_id}[("{(escaped)}")]')
            elif ntype == 'backend':
                lines.append(f'        {node_id}["{escaped}"]')
            else:
                lines.append(f'        {node_id}["{escaped}"]')
        lines.append('    end')
    
    # Edges
    for edge in edges:
        from_id = mermaid_node_id(edge['from'])
        to_id = mermaid_node_id(edge['to'])
        label = edge.get('label', '')
        if label:
            lines.append(f'    {from_id} -->|{escape_mermaid(label)}| {to_id}')
        else:
            lines.append(f'    {from_id} --> {to_id}')
    
    return '\n'.join(lines)


def convert_json_to_mermaid(json_path: Path) -> str:
    """Convert any archify JSON to Mermaid based on diagram_type."""
    with open(json_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    diagram_type = data.get('diagram_type', 'architecture')
    
    if diagram_type == 'architecture':
        return convert_architecture_to_mermaid(data)
    elif diagram_type == 'workflow':
        return convert_workflow_to_mermaid(data)
    else:
        # Try to infer from structure
        if 'lanes' in data:
            return convert_workflow_to_mermaid(data)
        return convert_architecture_to_mermaid(data)


def main():
    json_files = [
        'q_guardian_arch.archify.json',
        'q_guardian_flow.archify.json', 
        'q_guardian_training.archify.json'
    ]
    
    output_dir = Path('.')
    
    for json_file in json_files:
        path = Path(json_file)
        if not path.exists():
            print(f"SKIP: {json_file} not found")
            continue
        
        print(f"Converting {json_file}...")
        try:
            mermaid = convert_json_to_mermaid(path)
            output_file = output_dir / (path.stem.replace('.archify', '') + '.mmd')
            output_file.write_text(mermaid, encoding='utf-8')
            print(f"  -> {output_file}")
        except Exception as e:
            print(f"  ERROR: {e}")


if __name__ == '__main__':
    main()
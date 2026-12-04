#!/usr/bin/env python3
"""
Convert Markdown files to professionally formatted PDFs.
Uses built-in fpdf2 fonts (Helvetica, Courier).
"""

import os
import re
from pathlib import Path
from fpdf import FPDF


class MarkdownPDF(FPDF):
    """Extended FPDF class for markdown rendering using built-in fonts."""
    
    def __init__(self):
        super().__init__()
        self.set_auto_page_break(auto=True, margin=20)
        
    def header(self):
        if self.page_no() > 1:
            self.set_font("Helvetica", "I", 8)
            self.set_text_color(100, 100, 100)
            self.cell(0, 5, "Q-Guardian Technical Documentation", align="L")
            self.cell(0, 5, f"Page {self.page_no()}", align="R", new_x="LMARGIN", new_y="NEXT")
            self.line(10, 12, 200, 12)
            self.ln(3)
    
    def footer(self):
        self.set_y(-15)
        self.set_font("Helvetica", "I", 7)
        self.set_text_color(130, 130, 130)
        self.cell(0, 10, f"Generated from commit 705f034 (v1.1.0) | {self.page_no()}", align="C")

    def add_title_page(self, title, subtitle, date):
        self.add_page()
        self.ln(60)
        self.set_font("Helvetica", "B", 28)
        self.set_text_color(20, 50, 100)
        self.multi_cell(0, 14, title, align="C")
        self.ln(8)
        self.set_font("Helvetica", "", 16)
        self.set_text_color(60, 60, 60)
        self.multi_cell(0, 10, subtitle, align="C")
        self.ln(15)
        self.set_font("Helvetica", "", 12)
        self.set_text_color(100, 100, 100)
        self.cell(0, 8, date, align="C", new_x="LMARGIN", new_y="NEXT")
        self.ln(30)
        self.set_draw_color(20, 50, 100)
        self.set_line_width(0.5)
        self.line(60, self.get_y(), 150, self.get_y())


class MarkdownConverter:
    """Convert markdown text to PDF using fpdf2."""
    
    def __init__(self, pdf):
        self.pdf = pdf
        self.in_code_block = False
        self.in_table = False
        self.table_rows = []
        
    def parse_and_render(self, md_text):
        """Parse markdown and render to PDF."""
        lines = md_text.split('\n')
        i = 0
        
        while i < len(lines):
            line = lines[i]
            
            if line.startswith('```'):
                end = self._find_code_block_end(lines, i)
                lang = line[3:].strip()
                code_lines = lines[i + 1:end]
                self._render_code_block(code_lines)
                i = end
                i += 1
                continue
                
            if line.startswith('|') and '|' in line[1:]:
                if not self.in_table:
                    self.in_table = True
                    self.table_rows = []
                self.table_rows.append(line)
            else:
                if self.in_table:
                    self._render_table()
                    self.in_table = False
                    self.table_rows = []
                
                if line.startswith('#'):
                    self._render_heading(line)
                elif line.startswith('- ') or line.startswith('* '):
                    self._render_list_item(line, 0)
                elif line.startswith('  - ') or line.startswith('  * '):
                    self._render_list_item(line, 1)
                elif re.match(r'^\d+\.\s', line):
                    self._render_paragraph(line)
                elif line.startswith('> '):
                    self._render_blockquote(line)
                elif line.strip() in ('---', '***'):
                    self._render_horizontal_rule()
                elif line.strip() == '':
                    self.pdf.ln(4)
                else:
                    self._render_paragraph(line)
            
            i += 1
        
        if self.in_table:
            self._render_table()
    
    def _find_code_block_end(self, lines, start):
        for j in range(start + 1, len(lines)):
            if lines[j].startswith('```'):
                return j
        return len(lines) - 1
    
    def _render_code_block(self, code_lines):
        self.pdf.ln(3)
        
        self.pdf.set_font("Courier", "", 7.5)
        self.pdf.set_text_color(40, 40, 60)
        self.pdf.set_fill_color(240, 240, 245)
        self.pdf.set_draw_color(180, 180, 190)
        
        x = self.pdf.get_x()
        w = self.pdf.w - self.pdf.l_margin - self.pdf.r_margin
        line_height = 4
        
        for code_line in code_lines:
            if self.pdf.get_y() + line_height > self.pdf.h - 20:
                self.pdf.add_page()
            self.pdf.set_x(x + 2)
            self.pdf.cell(w - 4, line_height, self._sanitize_text(code_line[:120]), new_x="LMARGIN", new_y="NEXT")
        
        self.pdf.ln(3)
    
    def _render_table(self):
        if not self.table_rows:
            return
            
        self.pdf.ln(2)
        
        # Parse table rows
        parsed_rows = []
        for row in self.table_rows:
            cells = [self._sanitize_text(cell.strip()) for cell in row.split('|')[1:-1]]
            parsed_rows.append(cells)
        
        if not parsed_rows:
            return
        
        # Calculate column widths
        col_count = max(len(r) for r in parsed_rows)
        max_widths = [0] * col_count
        
        for row in parsed_rows:
            for i, cell in enumerate(row):
                if i < col_count:
                    text_width = self.pdf.get_string_width(cell) + 4
                    max_widths[i] = max(max_widths[i], min(text_width, 80))
        
        total_width = sum(max_widths)
        page_width = self.pdf.w - self.pdf.l_margin - self.pdf.r_margin
        if total_width > page_width:
            scale = page_width / total_width
            max_widths = [w * scale for w in max_widths]
        
        # Render header
        self.pdf.set_font("Helvetica", "B", 7)
        self.pdf.set_fill_color(30, 60, 110)
        self.pdf.set_text_color(255, 255, 255)
        self.pdf.set_draw_color(30, 60, 110)
        
        header = parsed_rows[0]
        for i, cell in enumerate(header):
            if i < len(max_widths):
                self.pdf.cell(max_widths[i], 6, self._sanitize_text(cell[:50]), border=1, fill=True, align="C")
        self.pdf.ln()
        
        # Render data rows (skip separator row)
        self.pdf.set_font("Helvetica", "", 6.5)
        self.pdf.set_text_color(40, 40, 40)
        
        data_rows = parsed_rows[2:] if len(parsed_rows) > 2 else parsed_rows[1:]
        for row_idx, row in enumerate(data_rows):
            if self.pdf.get_y() + 6 > self.pdf.h - 20:
                self.pdf.add_page()
                # Re-render header on new page
                self.pdf.set_font("Helvetica", "B", 7)
                self.pdf.set_fill_color(30, 60, 110)
                self.pdf.set_text_color(255, 255, 255)
                for i, cell in enumerate(header):
                    if i < len(max_widths):
                        self.pdf.cell(max_widths[i], 6, self._sanitize_text(cell[:50]), border=1, fill=True, align="C")
                self.pdf.ln()
                self.pdf.set_font("Helvetica", "", 6.5)
                self.pdf.set_text_color(40, 40, 40)
            
            fill = row_idx % 2 == 0
            if fill:
                self.pdf.set_fill_color(245, 248, 255)
            else:
                self.pdf.set_fill_color(255, 255, 255)
            
            for i, cell in enumerate(row):
                if i < len(max_widths):
                    align = "L" if i == 0 else "C"
                    self.pdf.cell(max_widths[i], 5.5, self._sanitize_text(cell[:60]), border=1, fill=fill, align=align)
            self.pdf.ln()
        
        self.pdf.ln(4)
    
    def _render_heading(self, line):
        level = len(line) - len(line.lstrip('#'))
        text = self._sanitize_text(line.lstrip('#').strip())
        
        self.pdf.ln(3)
        if level == 1:
            self.pdf.set_font("Helvetica", "B", 20)
            self.pdf.set_text_color(20, 50, 100)
            self.pdf.multi_cell(0, 10, text)
            self.pdf.set_draw_color(20, 50, 100)
            self.pdf.set_line_width(0.6)
            self.pdf.line(10, self.pdf.get_y(), 200, self.pdf.get_y())
        elif level == 2:
            self.pdf.set_font("Helvetica", "B", 16)
            self.pdf.set_text_color(30, 70, 120)
            self.pdf.multi_cell(0, 9, text)
            self.pdf.set_draw_color(30, 70, 120)
            self.pdf.set_line_width(0.3)
            self.pdf.line(10, self.pdf.get_y(), 180, self.pdf.get_y())
        elif level == 3:
            self.pdf.set_font("Helvetica", "B", 13)
            self.pdf.set_text_color(50, 80, 130)
            self.pdf.multi_cell(0, 8, text)
        else:
            self.pdf.set_font("Helvetica", "B", 11)
            self.pdf.set_text_color(70, 70, 70)
            self.pdf.multi_cell(0, 7, text)
        self.pdf.ln(3)
    
    def _render_list_item(self, line, level):
        indent = 10 + level * 6
        text = line.strip()
        bullet = "*" if level == 0 else "-"
        
        self.pdf.set_x(self.pdf.l_margin + indent)
        self.pdf.set_font("Helvetica", "", 9)
        self.pdf.set_text_color(50, 50, 50)
        
        bullet_text = f"{bullet} {self._sanitize_text(text[2:].strip())}"
        self.pdf.multi_cell(self.pdf.w - self.pdf.l_margin - self.pdf.r_margin - indent, 5, bullet_text)
        self.pdf.ln(1)
    
    def _render_blockquote(self, line):
        self.pdf.set_font("Helvetica", "I", 9)
        self.pdf.set_text_color(80, 80, 80)
        self.pdf.set_fill_color(235, 240, 250)
        x = self.pdf.get_x()
        self.pdf.set_x(x + 5)
        self.pdf.cell(2, 5, "", fill=True)
        self.pdf.multi_cell(self.pdf.w - self.pdf.l_margin - self.pdf.r_margin - 7, 5, self._sanitize_text(line[2:].strip()))
        self.pdf.ln(2)
    
    def _render_horizontal_rule(self):
        self.pdf.ln(3)
        self.pdf.set_draw_color(150, 150, 160)
        self.pdf.set_line_width(0.4)
        self.pdf.line(10, self.pdf.get_y(), 200, self.pdf.get_y())
        self.pdf.ln(5)
    
    def _render_paragraph(self, line):
        # Handle inline formatting - strip markdown syntax
        text = self._process_inline_formatting(line)
        
        self.pdf.set_font("Helvetica", "", 9)
        self.pdf.set_text_color(40, 40, 40)
        self.pdf.multi_cell(0, 5, text)
        self.pdf.ln(1)
    
    def _sanitize_text(self, text):
        """Replace Unicode characters with ASCII equivalents for core fonts."""
        # Box drawing characters
        text = (text
            .replace('\u2500', '-')
            .replace('\u2501', '-')
            .replace('\u2502', '|')
            .replace('\u2503', '|')
            .replace('\u250c', '+')
            .replace('\u250f', '+')
            .replace('\u2510', '+')
            .replace('\u2513', '+')
            .replace('\u2514', '+')
            .replace('\u2517', '+')
            .replace('\u2518', '+')
            .replace('\u251b', '+')
            .replace('\u251c', '+')
            .replace('\u251d', '+')
            .replace('\u2524', '+')
            .replace('\u252b', '+')
            .replace('\u2534', '+')
            .replace('\u253b', '+')
            .replace('\u253c', '+')
            .replace('\u254b', '+')
            .replace('\u2550', '=')
            .replace('\u2551', '|')
            .replace('\u2552', '+')
            .replace('\u2553', '+')
            .replace('\u2554', '+')
            .replace('\u2555', '+')
            .replace('\u2556', '+')
            .replace('\u2557', '+')
            .replace('\u2558', '+')
            .replace('\u2559', '+')
            .replace('\u255a', '+')
            .replace('\u255b', '+')
            .replace('\u255c', '+')
            .replace('\u255d', '+')
            .replace('\u255e', '+')
            .replace('\u255f', '+')
            .replace('\u2560', '+')
            .replace('\u2561', '+')
            .replace('\u2562', '+')
            .replace('\u2563', '+')
            .replace('\u2564', '+')
            .replace('\u2565', '+')
            .replace('\u2566', '+')
            .replace('\u2567', '+')
            .replace('\u2568', '+')
            .replace('\u2569', '+')
            .replace('\u256a', '+')
            .replace('\u256b', '+')
            .replace('\u256c', '+')
            .replace('\u256d', '+')
            .replace('\u256e', '+')
            .replace('\u256f', '+')
            .replace('\u2570', '+')
            .replace('\u2571', '+')
            .replace('\u2572', '+')
            .replace('\u2573', '+')
            .replace('\u2574', '+')
            .replace('\u2575', '+')
            .replace('\u2576', '+')
            .replace('\u2577', '+')
            .replace('\u2578', '+')
            .replace('\u2579', '+')
            .replace('\u257a', '+')
            .replace('\u257b', '+')
            .replace('\u257c', '+')
            .replace('\u257d', '+')
            .replace('\u257e', '+')
            .replace('\u257f', '+')
        )
        # Triangle/arrow characters
        text = (text
            .replace('\u25b2', '^')
            .replace('\u25b3', '^')
            .replace('\u25b4', '^')
            .replace('\u25b5', '>')
            .replace('\u25b6', '>')
            .replace('\u25b7', '>')
            .replace('\u25b8', '>')
            .replace('\u25bc', 'v')
            .replace('\u25bd', 'v')
            .replace('\u25be', 'v')
            .replace('\u25bf', 'v')
            .replace('\u25c0', '<')
            .replace('\u25c1', '<')
            .replace('\u25c2', '<')
            .replace('\u25c3', '<')
            .replace('\u25e2', '<>')
            .replace('\u25e3', '<>')
            .replace('\u25e4', '<>')
            .replace('\u25e5', '<>')
        )
        # Common punctuation/symbols
        text = (text
            .replace('\u2014', '--')
            .replace('\u2013', '-')
            .replace('\u2018', "'")
            .replace('\u2019', "'")
            .replace('\u201c', '"')
            .replace('\u201d', '"')
            .replace('\u2022', '*')
            .replace('\u2023', '>')
            .replace('\u2024', '.')
            .replace('\u2025', '..')
            .replace('\u2026', '...')
            .replace('\u2030', 'per mille')
            .replace('\u2039', '<')
            .replace('\u203a', '>')
            .replace('\u2044', '/')
            .replace('\u20ac', 'EUR')
            .replace('\u2116', 'No.')
            .replace('\u2122', '(TM)')
            .replace('\u2190', '<-')
            .replace('\u2191', '^')
            .replace('\u2192', '->')
            .replace('\u2193', 'v')
            .replace('\u2194', '<->')
            .replace('\u2195', '<->')
            .replace('\u21a9', 'enter')
            .replace('\u21aa', 'enter')
            .replace('\u21b5', 'enter')
            .replace('\u21d0', '<=')
            .replace('\u21d1', '^')
            .replace('\u21d2', '=>')
            .replace('\u21d3', 'v')
            .replace('\u21d4', '<=>')
            .replace('\u2212', '-')
            .replace('\u2217', '*')
            .replace('\u221e', 'inf')
            .replace('\u2229', 'n')
            .replace('\u222a', 'u')
            .replace('\u2248', '~')
            .replace('\u2260', '!=')
            .replace('\u2264', '<=')
            .replace('\u2265', '>=')
            .replace('\u25aa', '[]')
            .replace('\u25ab', '[]')
            .replace('\u25cf', '*')
            .replace('\u25d0', 'o')
            .replace('\u25d1', 'o')
            .replace('\u25e6', '-')
            .replace('\u2605', '*')
            .replace('\u2606', '*')
            .replace('\u2610', '[ ]')
            .replace('\u2611', '[x]')
            .replace('\u2612', '[x]')
            .replace('\u2665', 'heart')
            .replace('\u2713', 'v')
            .replace('\u2714', 'v')
            .replace('\u2717', 'x')
            .replace('\u2718', 'x')
            .replace('\u274c', 'x')
            .replace('\u274e', 'x')
            .replace('\u2795', '+')
            .replace('\u2796', '-')
            .replace('\u27a1', '->')
            .replace('\u2934', '>')
            .replace('\u2935', '>')
            .replace('\u2b1c', '[]')
            .replace('\u2b1d', '[]')
            .replace('\u2b55', '[]')
            .replace('\u2b58', '[]')
            .replace('\u203c', '!!')
            .replace('\u2049', '!?')
            .replace('\u26a0', '!')
            .replace('\u26a1', '!')
            .replace('\u2705', 'OK')
            .replace('\u2709', 'email')
            .replace('\u270f', 'pen')
            .replace('\u2716', 'x')
            .replace('\u2728', '*')
            .replace('\u2753', '?')
            .replace('\u2754', '?')
            .replace('\u2755', '?')
            .replace('\u2757', '!')
            .replace('\u2764', 'heart')
            .replace('\u2b50', '*')
            .replace('\u3000', ' ')
            .replace('\u3001', ',')
            .replace('\u3002', '.')
            .replace('\ufeff', '')
            .replace('\u00a0', ' ')
            .replace('\u00a3', 'GBP')
            .replace('\u00a2', 'cent')
            .replace('\u00a9', '(c)')
            .replace('\u00ae', '(R)')
            .replace('\u00b1', '+/-')
            .replace('\u00d7', 'x')
            .replace('\u00f7', '/')
        )
        return text
    
    def _process_inline_formatting(self, text):
        # Strip markdown inline formatting
        text = re.sub(r'\*\*(.+?)\*\*', r'\1', text)
        text = re.sub(r'(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)', r'\1', text)
        text = re.sub(r'`(.+?)`', r'\1', text)
        text = re.sub(r'\[(.+?)\]\(.+?\)', r'\1', text)
        return self._sanitize_text(text)


def convert_markdown_to_pdf(md_path, pdf_path):
    """Convert a markdown file to PDF."""
    print(f"Converting {md_path} -> {pdf_path}")
    
    with open(md_path, 'r', encoding='utf-8') as f:
        md_content = f.read()
    
    pdf = MarkdownPDF()
    pdf.set_margins(15, 15, 15)
    
    # Extract title from first heading
    title_match = re.search(r'^#\s+(.+)$', md_content, re.MULTILINE)
    title = title_match.group(1) if title_match else "Q-Guardian Document"
    # Sanitize title for core fonts
    title = (title
        .replace('\u2014', '--')
        .replace('\u2013', '-')
        .replace('\u2018', "'")
        .replace('\u2019', "'")
        .replace('\u201c', '"')
        .replace('\u201d', '"')
        .replace('\u2022', '*')
        .replace('\u25e6', '-')
        .replace('\u2026', '...'))
    
    pdf.add_title_page(
        title=title,
        subtitle="Technical Audit & Roadmap Report",
        date="August 2026 | Q-Guardian v1.1.0"
    )
    
    converter = MarkdownConverter(pdf)
    converter.parse_and_render(md_content)
    
    pdf.output(pdf_path)
    print(f"  -> Generated {pdf_path} ({pdf.page_no()} pages)")


def main():
    audit_dir = Path(__file__).parent
    
    files = [
        "q_guardian_4_person_roadmap.md",
        "q_guardian_complete_implementation_audit.md"
    ]
    
    for md_file in files:
        md_path = audit_dir / md_file
        pdf_path = audit_dir / md_file.replace('.md', '.pdf')
        
        if md_path.exists():
            convert_markdown_to_pdf(md_path, pdf_path)
        else:
            print(f"File not found: {md_path}")


if __name__ == "__main__":
    main()
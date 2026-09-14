#!/usr/bin/env python3
"""Fix text file issues: convert CRLF to LF and remove trailing whitespace."""
import sys
from pathlib import Path

def fix_file(file_path: Path) -> bool:
    """Fix text issues in a single file. Returns True if changes were made."""
    with open(file_path, 'r', encoding='utf-8', newline='') as f:
        content = f.read()
    
    # Split into lines preserving empty lines
    lines = content.splitlines(keepends=False)
    
    # Remove trailing whitespace from each line
    fixed_lines = [line.rstrip() for line in lines]
    
    # Join with LF and ensure final newline
    fixed_content = '\n'.join(fixed_lines)
    if fixed_content and not fixed_content.endswith('\n'):
        fixed_content += '\n'
    
    # Check if changes were made
    if content != fixed_content:
        with open(file_path, 'w', encoding='utf-8', newline='\n') as f:
            f.write(fixed_content)
        return True
    return False

if __name__ == '__main__':
    files = sys.argv[1:] if len(sys.argv) > 1 else []
    if not files:
        print("Usage: fix_text_issues.py <file1> <file2> ...")
        sys.exit(1)
    
    changed = []
    for file_arg in files:
        file_path = Path(file_arg)
        if not file_path.exists():
            print(f"Error: {file_path} does not exist", file=sys.stderr)
            continue
        if fix_file(file_path):
            changed.append(str(file_path))
    
    if changed:
        print(f"Fixed {len(changed)} file(s):")
        for f in changed:
            print(f"  {f}")
    else:
        print("No changes needed.")

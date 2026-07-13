#!/usr/bin/env python3
"""Replace all `unsafe { PARAMS.X }` patterns with `get_params().X`
across the eval module.  Handles tuple field access (`.0`, `.1`),
array indexing, and multiline patterns."""

import os
import re
import glob

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Files to process
files = glob.glob(os.path.join(ROOT, "src/eval/*.rs")) + \
        [os.path.join(ROOT, "src/diagnostics/mod.rs")]

# Pattern: unsafe { crate::eval::params::PARAMS.XXX } or (unsafe { ... }).0 etc.
# The XXX can be FIELD, FIELD.IDX, FIELD.METHOD, etc.
# We match the full unsafe block and extract what follows PARAMS.

UNSAFE_RE = re.compile(
    r'unsafe\s*\{\s*crate::eval::params::PARAMS\.'
    r'([A-Z_]+(?:\[[^\]]+\])?(?:\.[0-9]+(?:\.[a-z_]+\([^)]*\))?)?)'  # field + optional [idx] + .0/.1 + .method()
    r'\s*\}'
)

# For inside eval/ module, just PARAMS (no crate path)
UNSAFE_SHORT_RE = re.compile(
    r'unsafe\s*\{\s*PARAMS\.'
    r'([A-Z_]+(?:\[[^\]]+\])?(?:\.[0-9]+(?:\.[a-z_]+\([^)]*\))?)?)'
    r'\s*\}'
)

def replace_in_file(filepath):
    with open(filepath) as f:
        content = f.read()
    original = content

    # Replace full-path references: unsafe { crate::eval::params::PARAMS.X } -> get_params().X
    content = UNSAFE_RE.sub(r'crate::eval::params::get_params().\1', content)

    # Replace short-path references (inside eval/): unsafe { PARAMS.X } -> get_params().X
    content = UNSAFE_SHORT_RE.sub(r'get_params().\1', content)

    # Handle the special case in diagnostics/mod.rs:
    # unsafe { crate::eval::params::PARAMS = loaded_params; }
    content = content.replace(
        'unsafe {\n            crate::eval::params::PARAMS = loaded_params;\n        }',
        'crate::eval::params::set_params(loaded_params);'
    )

    if content != original:
        with open(filepath, 'w') as f:
            f.write(content)
        return True
    return False

def main():
    changed = []
    for f in sorted(files):
        if os.path.exists(f) and replace_in_file(f):
            changed.append(os.path.relpath(f, ROOT))

    if changed:
        print(f"Updated {len(changed)} files:")
        for f in changed:
            print(f"  {f}")
    else:
        print("No files changed.")

if __name__ == "__main__":
    main()

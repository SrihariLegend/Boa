import re
with open("tools/bake_params_fixed.py", "r") as f:
    lines = f.read().split("\n")

out = []
for line in lines:
    out.append(line)
    if "L('    pub fn as_mut_slice(&mut self) -> &mut [i32] {')" in line:
        pass
        

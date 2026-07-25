with open("tools/bake_params_fixed.py", "r") as f:
    text = f.read()

constraint_code = """
L('    pub fn enforce_constraints(&mut self) {')
for name, rtype in struct_fields:
    if "PENALTY" in name:
        if "i32" == rtype:
            L(f'        self.{name} = self.{name}.min(0);')
        elif "[i32;" in rtype:
            L(f'        for x in self.{name}.iter_mut() {{ *x = (*x).min(0); }}')
    elif "BONUS" in name or "WEIGHT" in name:
        if "i32" == rtype:
            L(f'        self.{name} = self.{name}.max(0);')
        elif "[i32;" in rtype:
            L(f'        for x in self.{name}.iter_mut() {{ *x = (*x).max(0); }}')
    elif "DIVISOR" in name:
        if "i32" == rtype:
            L(f'        self.{name} = self.{name}.max(1);')
        elif "[i32;" in rtype:
            L(f'        for x in self.{name}.iter_mut() {{ *x = (*x).max(1); }}')
    elif "REDUCTION" in name:
        if "i32" == rtype:
            L(f'        self.{name} = self.{name}.max(0);')
        elif "[i32;" in rtype:
            L(f'        for x in self.{name}.iter_mut() {{ *x = (*x).max(0); }}')
            
    if "KS_" in name and "REDUCTION" not in name:
        if "OPEN_FILE" in name or "SHELTER" in name:
            if "i32" == rtype:
                L(f'        self.{name} = self.{name}.max(0);')
            elif "[i32;" in rtype:
                L(f'        for x in self.{name}.iter_mut() {{ *x = (*x).max(0); }}')
                
    if any(x in name for x in ["ISOLATED_PAWN", "BACKWARD_PAWN", "DOUBLED_PAWN"]):
        if "i32" == rtype:
            L(f'        self.{name} = self.{name}.min(0);')
        elif "[i32;" in rtype:
            L(f'        for x in self.{name}.iter_mut() {{ *x = (*x).min(0); }}')

L('    }')
"""

# Insert before the end of the impl EvalParams block
# Wait, let's just make it output the function directly

import re

with open("src/tuner/eval.rs", "r") as f:
    text = f.read()

# We need to enforce constraints ON THE FLOAT SLICE as well.
# Otherwise, if the float slice drifts into negative territory for a strictly positive parameter,
# it will accumulate massive negative momentum, and the integer constraint will just snap it to 0
# for the evaluation, but the float will stay negative forever!

replacement = """
        // Convert accumulated floats to integers for evaluation
        for i in 0..num_params {
            current_params.as_mut_slice()[i] = current_slice[i].round() as i32;
        }
        current_params.enforce_constraints();
        
        // Sync the constraints back to the float slice so it doesn't drift forever
        // into negative/positive infinity against a hard constraint wall!
        for i in 0..num_params {
            // If the integer constraint clamped the value, clamp the float too!
            let clamped_int = current_params.as_slice()[i];
            let raw_float = current_slice[i];
            
            // If the float is wildly outside the clamped int (e.g. float is -5.0 but int was clamped to 0)
            // we should pull the float back to the boundary so it doesn't build up infinite "ghost" momentum.
            if (raw_float - clamped_int as f64).abs() > 1.0 {
                current_slice[i] = clamped_int as f64;
            }
        }
"""

text = re.sub(r"// Convert accumulated floats to integers for evaluation[\s\S]*?// \(Only enforce constraints on the float slice if it violates boundaries\)", replacement.strip(), text)

with open("src/tuner/eval.rs", "w") as f:
    f.write(text)

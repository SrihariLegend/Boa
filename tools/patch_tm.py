import re

with open("src/search/root.rs", "r") as f:
    text = f.read()

# The user is correct. The engineering doc says:
# "Clamp to reasonable bounds (never exceed hard limit, never go below 10ms minimum)."
# It does NOT say "clamp the combined_factor to [0.5, 2.5]". That was an arbitrary addition.

# Removing the combined_factor clamp
text = text.replace("combined_factor = combined_factor.clamp(0.5, 2.5);", "")

with open("src/search/root.rs", "w") as f:
    f.write(text)

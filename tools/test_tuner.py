import sys, random
c_base = 2.0
a_base = 5.0
A = 10.0
alpha = 0.602
gamma = 0.101

for k in range(1, 10):
    ak = a_base / ((k + A) ** alpha)
    ck = c_base / (k ** gamma)
    print(f"k={k} ak={ak:.4f} ck={ck:.4f}")

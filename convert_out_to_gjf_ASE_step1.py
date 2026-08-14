import os
import ase.io

print("当前工作目录：")
print(os.getcwd())

print("\n当前目录下的 .out 文件：")
print([f for f in os.listdir() if f.endswith('.out')])

# 改成你真实的文件名
atoms = ase.io.read('DA_TS.out', index=-1)

ase.io.write(
    'output.gjf',
    atoms,
    method='B3LYP',
    basis='6-31G(d)',
    charge=0,
    mult=1
)

print("✅ 转换完成：output.gjf")
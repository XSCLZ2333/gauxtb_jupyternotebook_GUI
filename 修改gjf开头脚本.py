import os
import sys
import re

def modify_gjf_files(root_folder):
    """
    遍历文件夹及其子文件夹，修改所有.gjf文件的开头部分
    根据图片中的格式要求设置固定开头
    """
    
    # 统计处理的文件数量
    file_count = 0
    error_files = []
    
    # 遍历文件夹和子文件夹
    for foldername, subfolders, filenames in os.walk(root_folder):
        for filename in filenames:
            if filename.endswith('.gjf'):
                file_path = os.path.join(foldername, filename)
                
                try:
                    # 读取文件内容
                    with open(file_path, 'r', encoding='utf-8') as file:
                        content = file.readlines()
                    
                    # 获取不带扩展名的文件名
                    base_name = os.path.splitext(filename)[0]
                    
                    # 构建新的文件开头（根据图片格式）
                    new_content = []
                    
                    # 第一行：内存设置（固定，红色框内容）
                    new_content.append("%mem=30GB\n")
                    
                    # 第二行：处理器数设置（固定，红色框内容）
                    new_content.append("%nproc=20\n")
                    
                    # 第三行：检查点文件设置（蓝色框内容，文件名与源文件一致）
                    new_content.append(f"%chk={base_name}.chk\n")
                    
                    # 第四行：计算指令（固定，根据图片）
                    new_content.append("#p b3lyp def2svp opt=gdiis freq em=gd3bj scf=xqc\n")
                    
                    # 查找原文件中计算指令行之后的内容
                    # 通常计算指令行后是标题、电荷自旋多重度、坐标等
                    # 我们需要找到原文件中的第一个计算指令行（以#开头）
                    calc_line_index = -1
                    for i, line in enumerate(content):
                        if line.strip().startswith('#'):
                            calc_line_index = i
                            break
                    
                    if calc_line_index >= 0:
                        # 找到计算指令行后，跳过该行及其之前的链接0命令行
                        # 查找下一个非空行，这通常是标题或电荷自旋多重度
                        skip_lines = calc_line_index + 1
                        # 跳过所有以%开头的行（链接0命令）
                        while skip_lines > 0 and skip_lines < len(content) and content[skip_lines-1].strip().startswith('%'):
                            skip_lines -= 1
                        
                        # 添加剩余的内容
                        for i in range(skip_lines, len(content)):
                            # 跳过原文件中的链接0命令行和计算指令行（因为我们已经添加了新的）
                            line = content[i]
                            if line.strip().startswith('%') or line.strip().startswith('#'):
                                # 检查这一行是否是我们已经添加的内容
                                # 如果是内存或处理器数设置，跳过
                                if any(marker in line for marker in ['%mem', '%nproc', '%chk']):
                                    continue
                                # 如果是计算指令行，但我们已经添加了新的，也跳过
                                if line.strip().startswith('#'):
                                    continue
                            new_content.append(line)
                    else:
                        # 如果没有找到#开头的行，保留从第5行开始的所有内容
                        # 跳过可能的前4行（链接0命令和计算指令行）
                        skip_lines = 0
                        for i, line in enumerate(content):
                            if skip_lines < 4 and (line.strip().startswith('%') or line.strip().startswith('#')):
                                skip_lines += 1
                                continue
                            new_content.append(line)
                    
                    # 将新内容写回文件
                    with open(file_path, 'w', encoding='utf-8') as file:
                        file.writelines(new_content)
                    
                    print(f"✓ 已处理: {file_path}")
                    file_count += 1
                    
                except Exception as e:
                    error_msg = f"✗ 处理失败: {file_path} - 错误: {str(e)}"
                    print(error_msg)
                    error_files.append(error_msg)
    
    # 显示处理结果
    print("\n" + "="*60)
    print("处理完成！")
    print(f"成功处理文件数: {file_count}")
    
    if error_files:
        print(f"处理失败文件数: {len(error_files)}")
        print("\n失败的文件列表:")
        for error in error_files:
            print(f"  {error}")
    else:
        print("所有文件处理成功！")

def get_folder_from_user():
    """
    获取用户输入的文件夹路径
    """
    if len(sys.argv) > 1:
        # 从命令行参数获取文件夹路径
        folder_path = sys.argv[1]
    else:
        # 交互式输入文件夹路径
        print("高斯输入文件(.gjf)批量修改工具")
        print("="*60)
        print("根据图片格式要求，将修改所有.gjf文件的开头为:")
        print("  %mem=30GB")
        print("  %nproc=20")
        print("  %chk=文件名.chk（自动与文件名保持一致）")
        print("  #p b3lyp def2svp opt=gdiis freq em=gd3bj scf=xqc")
        print("="*60)
        print("注意：将保留文件的其余部分（标题、分子坐标等）不变")
        print("="*60)
        
        folder_path = input("请输入要处理的文件夹路径: ").strip()
    
    # 去除可能的引号
    folder_path = folder_path.strip('"').strip("'")
    
    # 检查路径是否存在
    if not os.path.exists(folder_path):
        print(f"错误: 路径 '{folder_path}' 不存在！")
        return None
    
    if not os.path.isdir(folder_path):
        print(f"错误: '{folder_path}' 不是文件夹！")
        return None
    
    return folder_path

def main():
    """主函数"""
    
    # 获取文件夹路径
    folder_path = get_folder_from_user()
    
    if folder_path:
        # 显示确认信息
        print(f"\n将开始处理文件夹: {folder_path}")
        print("\n此操作将修改所有.gjf文件的以下内容：")
        print("1. 固定开头为：")
        print("   %mem=30GB")
        print("   %nproc=20")
        print("   %chk=文件名.chk（自动设置）")
        print("   #p b3lyp def2svp opt=gdiis freq em=gd3bj scf=xqc")
        print("\n注意：原始文件将被修改，建议先备份！")
        
        confirm = input("\n是否继续？(y/n): ").strip().lower()
        
        if confirm in ['y', 'yes', '是', '确认']:
            print("\n开始处理...")
            print("-"*60)
            modify_gjf_files(folder_path)
        else:
            print("操作已取消。")
    
    input("\n按Enter键退出...")

if __name__ == "__main__":
    main()
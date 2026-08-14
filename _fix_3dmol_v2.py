"""Rewrite on_preview3d_click to use IPython.display.Javascript instead of <script> tags"""
import json, sys

NB_PATH = 'd:/TEMP/ReBigCreative/gauxtb_gui.ipynb'

with open(NB_PATH, 'r', encoding='utf-8') as f:
    nb = json.load(f)

# Find the GUI cell
target_cell = None
for i, cell in enumerate(nb['cells']):
    if cell['cell_type'] == 'code':
        src = ''.join(cell['source'])
        if 'def on_preview3d_click' in src:
            target_cell = cell
            break

if target_cell is None:
    print('ERROR: Could not find cell with on_preview3d_click')
    sys.exit(1)

src_lines = target_cell['source']

# 1) Fix import: add Javascript
for idx, line in enumerate(src_lines):
    if 'from IPython.display import display, clear_output, HTML' in line:
        src_lines[idx] = line.replace(
            'from IPython.display import display, clear_output, HTML',
            'from IPython.display import display, clear_output, HTML, Javascript'
        )
        print(f'Fixed import at line {idx}')
        break

# 2) Find on_preview3d_click boundaries
handler_start = None
handler_end = None
for idx, line in enumerate(src_lines):
    if 'def on_preview3d_click(b):' in line:
        handler_start = idx
    if handler_start is not None and idx > handler_start:
        # The handler ends at the next blank line followed by a def/class
        if line.strip() == '' and idx + 1 < len(src_lines) and (src_lines[idx + 1].startswith('def ') or src_lines[idx + 1].startswith('class ')):
            handler_end = idx
            break

if handler_start is None or handler_end is None:
    print(f'ERROR: Could not find handler. start={handler_start} end={handler_end}')
    sys.exit(1)

print(f'Handler at lines [{handler_start}..{handler_end}]')

# 3) Find _atoms_to_3dmol_html boundaries
func_start = None
func_end = None
for idx, line in enumerate(src_lines):
    if 'def _atoms_to_3dmol_html' in line:
        func_start = idx
    if func_start is not None and idx > func_start and line.strip() == 'return html':
        func_end = idx
        break

if func_start is not None and func_end is not None:
    # Include trailing blank line
    if func_end + 1 < len(src_lines) and src_lines[func_end + 1].strip() == '':
        func_end += 1
    print(f'Old function at lines [{func_start}..{func_end}]')
else:
    print(f'No old function found (start={func_start}, end={func_end})')

# 4) Build new handler code
new_handler = '''def on_preview3d_click(b):
    """3D 结构预览：读取 .out 最后一帧，3Dmol.js 内嵌显示球棍模型"""
    # 优先使用 state.current_out，否则用当前 GJF 同目录的 .out
    out_path = ""
    if state.current_out and Path(state.current_out).exists():
        out_path = state.current_out
    else:
        gjf_path = gjf_input.value.strip()
        if gjf_path:
            candidate = Path(gjf_path).with_suffix('.out')
            if candidate.exists():
                out_path = str(candidate)
    
    if not out_path or not Path(out_path).exists():
        log("❌ 未找到 .out 文件！请先完成计算", "error")
        return
    
    log(f"🔬 3D 预览: {Path(out_path).name}", "info")
    
    try:
        import ase.io
        import json as _json
        import random
        atoms = ase.io.read(out_path, index=-1)
        fname = Path(out_path).name
        positions = atoms.get_positions()
        symbols = atoms.get_chemical_symbols()
        n = len(atoms)
        
        # 生成 XYZ 格式字符串
        xyz_lines = [str(n), fname]
        for i in range(n):
            xyz_lines.append(
                f"{symbols[i]}  {positions[i][0]:.6f}  {positions[i][1]:.6f}  {positions[i][2]:.6f}"
            )
        xyz_data = "\\n".join(xyz_lines)
        xyz_json = _json.dumps(xyz_data)
        
        div_id = f"mol3d_{random.randint(10000,99999)}"
        
        # 清空旧内容，显示容器 div
        preview3d_output.outputs = ()
        container_html = (
            '<div style="border:2px solid #4CAF50; border-radius:8px; padding:8px; background:#f9f9f9;">'
            '<div style="text-align:center; margin-bottom:4px; font-weight:bold; color:#2e7d32;">'
            '\\U0001f52c ' + fname + ' \\u2014 ' + str(n) + ' \\u4e2a\\u539f\\u5b50 \\u2014 \\u9f20\\u6807\\u62d6\\u62fd\\u65cb\\u8f6c / \\u6eda\\u8f6e\\u7f29\\u653e'
            '</div>'
            '<div id="' + div_id + '" style="width:100%; height:400px; border:1px solid #ccc; border-radius:4px;"></div>'
            '</div>'
        )
        with preview3d_output:
            display(HTML(container_html))
        
        # 用 IPython.display.Javascript 加载 3Dmol.js（绕过 CSP 限制）
        _3DMOL_CDN = "https://3Dmol.org/build/3Dmol-min.js"
        
        load_js = Javascript(src=_3DMOL_CDN)
        init_js_code = (
            '(function() {\\n'
            '  var xyzData = ' + xyz_json + ';\\n'
            '  var divId = "' + div_id + '";\\n'
            '  var maxRetry = 50;\\n'
            '  function tryInit() {\\n'
            '    var div = document.getElementById(divId);\\n'
            '    if (!div) {\\n'
            '      if (--maxRetry > 0) requestAnimationFrame(tryInit);\\n'
            '      return;\\n'
            '    }\\n'
            '    if (typeof $3Dmol === "undefined") {\\n'
            '      if (--maxRetry > 0) { requestAnimationFrame(tryInit); return; }\\n'
            '      div.innerHTML = \\'<p style="color:red;padding:20px;">❌ 3Dmol.js 未能加载，请检查网络连接</p>\\';\\n'
            '      return;\\n'
            '    }\\n'
            '    try {\\n'
            '      var viewer = $3Dmol.createViewer(div, {backgroundColor: "white"});\\n'
            '      viewer.addModel(xyzData, "xyz");\\n'
            '      viewer.setStyle({}, {stick: {radius: 0.15}, sphere: {scale: 0.3}});\\n'
            '      viewer.zoomTo();\\n'
            '      viewer.render();\\n'
            '      viewer.spin("y");\\n'
            '    } catch(e) {\\n'
            '      div.innerHTML = \\'<p style="color:red;padding:20px;">❌ 3Dmol 渲染失败: \\' + e.message + \\'</p>\\';\\n'
            '    }\\n'
            '  }\\n'
            '  requestAnimationFrame(tryInit);\\n'
            '})();'
        )
        init_js = Javascript(data=init_js_code)
        
        with preview3d_output:
            display(load_js)
            display(init_js)
        
        log("   ✅ 3D 结构已发送渲染 (" + str(n) + " 个原子)", "success")
    except ImportError:
        log("   ❌ ASE 库未安装！请运行: pip install ase", "error")
    except Exception as e:
        log(f"   ❌ 预览失败: {e}", "error")

'''

new_handler_lines = [line + '\n' for line in new_handler.split('\n')]

# 5) Apply changes - work backwards to preserve line numbers
if func_start is not None and func_end is not None:
    # Remove old function
    src_lines[func_start:func_end + 1] = []
    print(f'Removed old function (lines {func_start}-{func_end})')

    # Recalculate handler position (it's before the function, so unchanged)
    # But handler_end needs adjustment
    handler_end_old = handler_end
    removed_count = func_end - func_start + 1
    # handler is before func, so no shift needed

# Replace handler
src_lines[handler_start:handler_end + 1] = new_handler_lines
print(f'Replaced handler (lines {handler_start}-{handler_end}) with {len(new_handler_lines)} new lines')

# Verify
full_src = ''.join(src_lines)
assert '_atoms_to_3dmol_html' not in full_src, 'Old function still present!'
assert 'Javascript(src=' in full_src, 'Javascript(src=) not found!'
assert 'on_preview3d_click' in full_src, 'Handler missing!'
print('All checks passed.')

target_cell['source'] = src_lines

with open(NB_PATH, 'w', encoding='utf-8') as f:
    json.dump(nb, f, indent=1, ensure_ascii=False)
    f.write('\n')

print('Notebook updated successfully!')

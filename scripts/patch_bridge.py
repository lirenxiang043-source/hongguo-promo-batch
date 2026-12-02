# -*- coding: utf-8 -*-
"""豆包桥接自检与 15s 时长补丁（skill 前置必备）。

为什么需要它
------------
skill 的 gen_one.py 只在请求体里写 'duration': 15，那只是"想要 15s"。
豆包网页的时长控件是 div[role=slider]，真实值在 aria-valuenow/aria-valuetext，
JS 改 .value 无效。真正把滑块推到 15s 靠的是桥接客户端 app.asar 里
page-composer.js 的"真实键盘驱动"代码（读 max → End 到最大档 → 面板关闭前校验）。

如果你用的桥接是原版/旧版，里面是 JS 改值写法，滑块会停在豆包默认 10s，
于是"请求 15s、实际出 10s"。本脚本检测这一点，并尽力修复。

用法
----
  python patch_bridge.py check     # 自检：报告各补丁状态（不改动任何文件）
  python patch_bridge.py apply     # 尽力把 JS 改值时长块换成键盘驱动块（自动备份）
  python patch_bridge.py revert    # 从备份还原 asar
  python patch_bridge.py doctor    # check + 给出针对本机的一句话修复建议

自动发现 asar（按优先级）：
  1) 环境变量 HGP_ASAR 指定的 app.asar 路径
  2) 常见安装目录下搜索 doubao-video-workspace/resources/app.asar
  3) 当前盘符下有限深度搜索 app.asar
若你用的是不含 asar 的桥接（例如纯 HTTP 网关），check 会如实报 UNKNOWN，
此时请改用"已打过补丁的豆包多开客户端"，不要指望本脚本能修。

apply 采用等长替换（压缩文件内注释腾字节，保持 asar 文件长度与偏移不变），
这是本项目反复验证过的手法；直接重新打包 asar 会导致客户端起不来。
apply 仅在能精确识别原版 JS 改值块时成功；版本差异大时请用 doctor 的指引。
"""
import hashlib
import json
import os
import pathlib
import struct
import sys

REL = ['files', 'dist', 'files', 'main', 'files', 'main', 'files', 'page-composer.js']
REL_BRIDGE = ['files', 'dist', 'files', 'main', 'files', 'main', 'files', 'canvas-bridge.js']
BAK_SUFFIX = '.bak_before_patch_bridge'

# 键盘驱动版特征（已验证、能稳定出 15s）
KEYBOARD_MARKERS = ('verifiedDuration', 'sliderMax', "keyCode: 'End'", 'aria-valuenow')
# 原版 JS 改值特征（会停在默认 10s）
JSSET_MARKERS = ('Object.getOwnPropertyDescriptor(proto, \'value\')?.set', "durationApplied")

# 原版时长块锚点（JS 改值写法）——用于 apply 的起点识别
OLD_ANCHOR = "const durationApplied = await view.webContents.executeJavaScript(`(() => {"
OLD_END = "    // Close the popup by pressing Escape"

# 强化时长块模板：从本项目已验证 asar 提取的键盘驱动实现。
# apply 时用它整体替换从 OLD_ANCHOR 到 OLD_END 之间的原生时长处理代码。
NEW_BLOCK_TEMPLATE = r'''const targetSec = Math.min(30, Math.max(4, Math.round(duration)));
        const slider = await view.webContents.executeJavaScript(`(() => {
      const nodes = [...document.querySelectorAll('input[type=range],[role=slider]')].filter(n => {
        const r = n.getBoundingClientRect();
        return r.width > 0 && r.height > 0;
      });
      if (!nodes.length) return null;
      const n = nodes[0]; const r = n.getBoundingClientRect();
      const desc = Object.getOwnPropertyDescriptor(Object.getPrototypeOf(n), 'value');
      const raw = desc && desc.get ? desc.get.call(n) : n.value;
      const vmin = Number(n.min ?? n.getAttribute?.('aria-valuemin') ?? 0);
      const vmax = Number(n.max ?? n.getAttribute?.('aria-valuemax') ?? 0);
      const vstep = Number(n.step ?? 1) || 1;
      return {
        x: Math.round(r.left + r.width / 2), y: Math.round(r.top + r.height / 2),
        value: Number(raw), min: vmin, max: vmax, step: vstep
      };
    })()`);
        if (!slider) throw new Error('未找到时长滑块，已停止发送');
        await clickPoint(view, slider);
        await pause(200);
        if (slider.max > 0 && targetSec >= slider.max) {
            view.webContents.sendInputEvent({ type: 'keyDown', keyCode: 'End' });
            view.webContents.sendInputEvent({ type: 'keyUp', keyCode: 'End' });
        } else {
            view.webContents.sendInputEvent({ type: 'keyDown', keyCode: 'Home' });
            view.webContents.sendInputEvent({ type: 'keyUp', keyCode: 'Home' });
            const steps = Math.max(0, Math.round((targetSec - slider.min) / slider.step));
            for (let i = 0; i < steps; i += 1) {
                view.webContents.sendInputEvent({ type: 'keyDown', keyCode: 'ArrowRight' });
                view.webContents.sendInputEvent({ type: 'keyUp', keyCode: 'ArrowRight' });
            }
        }
        await pause(400);
'''


def find_asar():
    candidates = []
    env = os.environ.get('HGP_ASAR')
    if env:
        candidates.append(pathlib.Path(env))
    # 常见安装位置
    for base in ['D:/软件东东/doubao-video-workspace/resources/app.asar',
                 'C:/软件东东/doubao-video-workspace/resources/app.asar']:
        candidates.append(pathlib.Path(base))
    for c in candidates:
        if c.exists():
            return c
    # 有限深度搜索
    roots = []
    for drive in ['C:/Users/Administrator', 'D:/']:
        p = pathlib.Path(drive)
        if p.exists():
            roots.append(p)
    for root in roots:
        try:
            for p in root.rglob('app.asar'):
                if 'doubao' in str(p).lower() and 'resources' in str(p).lower():
                    return p
        except Exception:
            pass
    return None


def read_node(raw, rel):
    hs = struct.unpack('<I', raw[4:8])[0]
    jl = struct.unpack('<I', raw[12:16])[0]
    header = json.loads(raw[16:16 + jl].decode('utf-8'))
    node = header
    for k in rel:
        node = node[k]
    return 8 + hs + int(node['offset']), int(node['size']), int(node['offset'])


def get_file_text(raw, rel):
    try:
        off, size, _ = read_node(raw, rel)
        return raw[off:off + size].decode('utf-8', errors='ignore'), off, size
    except Exception:
        return None, None, None


def detect_duration(text):
    if not text:
        return 'UNKNOWN', '读不到 page-composer.js'
    kb = sum(1 for m in KEYBOARD_MARKERS if m in text)
    js = sum(1 for m in JSSET_MARKERS if m in text)
    if kb >= 3:
        return 'KEYBOARD', '键盘驱动版（End到最大档+校验）→ 能稳定出 15s ✓'
    if js >= 1:
        return 'JSSET', 'JS改值版 → 滑块停在默认 10s ✗ 需要打补丁'
    return 'UNKNOWN', '无法识别时长实现，客户端版本可能不同'


def detect_panelfix(text):
    if not text:
        return False
    return ('panelAlive' in text) or ('_rt' in text and 'ensureComposerMode' in text and 'loadURL' in text)


def cmd_check(asar, mode):
    if not asar:
        print('[asar] 未找到 app.asar。若你的桥接不含 Electron asar（纯 HTTP 网关），')
        print('       请确认它是否具备"时长键盘驱动"能力；否则改用已打补丁的豆包多开客户端。')
        print('RESULT=NO_ASAR')
        return 3
    raw = asar.read_bytes()
    print('[asar] %s' % asar)
    print('[asar] size=%d md5=%s' % (len(raw), hashlib.md5(raw).hexdigest()[:12]))
    pc, _, _ = get_file_text(raw, REL)
    cb, _, _ = get_file_text(raw, REL_BRIDGE)
    status, detail = detect_duration(pc)
    print('[时长] %s — %s' % (status, detail))
    print('[面板] panelfix: %s' % ('已打' if detect_panelfix(pc) else '未见（易报"未找到时长滑块"）'))
    if cb:
        rb = ('正在渲染' in cb and '已启动生成' in cb)
        print('[状态] 渲染识别补丁: %s' % ('已打' if rb else '未见（"正在渲染"会致12分钟超时）'))
    if status == 'KEYBOARD':
        print('RESULT=OK  可以直接跑 skill 批量出片。')
        return 0
    if status == 'JSSET':
        print('RESULT=NEED_PATCH  这就是"别人一直出10s"的根因。运行 apply 打补丁。')
        return 1
    print('RESULT=UNKNOWN  版本无法识别。请用 doctor 看建议。')
    return 2


def cmd_apply(asar):
    if not asar:
        raise SystemExit('未找到 app.asar，无法 apply。')
    raw = bytearray(asar.read_bytes())
    pc, off, size = get_file_text(bytes(raw), REL)
    if pc is None:
        raise SystemExit('asar 内找不到 page-composer.js')
    status, _ = detect_duration(pc)
    if status == 'KEYBOARD':
        print('已经是键盘驱动版，无需打补丁。')
        return 0
    i = pc.find(OLD_ANCHOR)
    j = pc.find(OLD_END, i + 1) if i >= 0 else -1
    if i < 0 or j < 0:
        print('无法精确定位原版时长块（版本差异大）。请用 doctor 看指引，不要强打。')
        return 2
    # 用强化块替换 [i, j) 区间
    newline = '\r\n' if '\r\n' in pc else '\n'
    new_block = NEW_BLOCK_TEMPLATE.replace('\n', newline)
    newpc = pc[:i] + new_block + pc[j:]
    delta = len(newpc.encode('utf-8')) - len(pc.encode('utf-8'))
    print('净增字节: %d' % delta)
    if delta > 0:
        lines = newpc.split(newline)
        freed = 0
        out = []
        for ln in lines:
            st = ln.strip()
            if freed < delta and st.startswith('//') and len(ln) > 24:
                freed += len(ln) + len(newline)
                continue
            out.append(ln)
        newpc = newline.join(out)
        freed2 = len(newpc.encode('utf-8')) - len(pc.encode('utf-8'))
        print('压缩注释后净增: %d' % freed2)
        delta = freed2
    if delta > 0:
        raise SystemExit('补丁比原文件大 %d 字节，等长替换失败；请改用已打补丁的客户端。' % delta)
    nb = newpc.encode('utf-8') + b' ' * (-delta)
    bak = asar.with_name(asar.name + BAK_SUFFIX)
    if not bak.exists():
        bak.write_bytes(bytes(raw))
        print('已备份: %s' % bak.name)
    raw[off:off + size] = nb
    asar.write_bytes(bytes(raw))
    print('已写入补丁，新 md5: %s' % hashlib.md5(nb).hexdigest()[:12])
    print('请重启豆包多开客户端使其生效，然后重跑 check。')
    return 0


def cmd_revert(asar):
    if not asar:
        raise SystemExit('未找到 app.asar')
    bak = asar.with_name(asar.name + BAK_SUFFIX)
    if not bak.exists():
        raise SystemExit('没有备份 %s' % bak)
    asar.write_bytes(bak.read_bytes())
    print('已从备份还原。')
    return 0


def cmd_doctor(asar):
    rc = cmd_check(asar, 'doctor')
    print('')
    print('--- 针对本机建议 ---')
    if rc == 0:
        print('无需操作。')
    elif rc == 1:
        print('1) 运行 python patch_bridge.py apply')
        print('2) 重启豆包多开客户端')
        print('3) 重跑 check 应为 RESULT=OK')
    elif rc == 2 or rc == 3:
        print('你的桥接客户端版本无法自动识别/打补丁。10s 硬拦截已在 gen_one.py 生效，')
        print('10s 片会被判失败并换号重出，不会流入发布。若想稳定出 15s，请改用')
        print('内置键盘驱动时长补丁的豆包多开客户端（与本项目同源）。')
    return 0


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else 'check'
    asar = find_asar()
    if mode == 'check':
        return cmd_check(asar, mode)
    if mode == 'apply':
        return cmd_apply(asar)
    if mode == 'revert':
        return cmd_revert(asar)
    if mode == 'doctor':
        return cmd_doctor(asar)
    print(__doc__)
    return 0


if __name__ == '__main__':
    sys.exit(main())

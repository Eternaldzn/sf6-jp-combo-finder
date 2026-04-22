import csv
import os
import re
import sys
from pathlib import Path

import numpy as np

BASE_DIR = Path(__file__).parent.parent
DATA_DIR = BASE_DIR / "data"

sys.stdout.reconfigure(encoding='utf-8')

# 缓存
_filter_cache = {}
_move_advantage_cache = {}

# 常量
CHAIN_CANCEL_MOVES = {'5LP', '2LP', '2LK'}
FILTERED_MOVES = {'HPHK', '6HPHK', 'MPMK', 'LPLK', '4LPLK', 'j.LPLK'}
FILTERED_FIRST_MOVES = {'2HK', '214K', '214KK', '214PP~214HP', '214P~214HP'}
DRIVE_RUSH_EXCLUDED_MOVES = {'2LK', '2LP', '5HK'}
SA_MAPPING = {'SA1': '236236P', 'SA2': '214214P', 'SA3': '236236K'}
DRIVE_SYSTEM_PREFIXES = ('HPHK', '6HPHK', 'MPMK', 'MPMK or 66')
# 特定招式取消窗口（默认在第1帧持续帧取消，此处配置为持续帧结束后）
SPECIAL_CANCEL_WINDOW = {
    '2MP': 4,
    '5MK': 3,
    '236LP': 18,
    '236MP': 14,
    '236HP': 14,
}

# 行号到招式类型的映射
ROW_TYPE_RANGES = [
    (1, 12, 'is_normal'),      # 地面普通攻击
    (13, 18, 'is_jumping'),    # 跳跃普通攻击
    (19, 22, 'is_command'),    # 指令普通攻击
    (23, 26, 'is_target_combo'), # 目标连段
    (27, 29, 'is_throw'),      # 投技
    (30, 35, 'is_drive_system'), # Drive System
    (36, 57, 'is_special'),    # 特殊技
    (58, 61, 'is_super'),      # 超必杀技
]


def parse_frame_value(value, default_none=True):
    """解析帧数值"""
    if value is None:
        return None if default_none else np.nan
    if isinstance(value, (int, float)):
        return int(value) if isinstance(value, int) or not np.isnan(value) else (None if default_none else np.nan)

    value = str(value).strip()
    if not value or value == '-':
        return None if default_none else np.nan

    # KD/HKD 格式
    if value.startswith(('KD', 'HKD')):
        match = re.search(r'[+-]?\s*(\d+)', value)
        return int(match.group(1)) if match else (None if default_none else np.nan)

    # +/- 开头的数字（包括 +8(+9), +25 Stagger）
    if value[0] in '+-':
        clean = value.split('(')[0].strip()
        try:
            return int(float(clean))
        except ValueError:
            match = re.search(r'[+-]?\s*(\d+)', clean)
            if match:
                return int(match.group(1))

    # x+(y~z) 格式（波动拳类 startup）：取最小值 x+y
    match = re.match(r'(\d+)\s*\+\s*\((\d+)\s*~\s*(\d+)\)', value)
    if match:
        return int(match.group(1)) + int(match.group(2))

    # x+y 格式：优先求和（如 14+8 -> 22），失败则取第一个数字
    if '+' in value:
        try:
            parts = value.split('+')
            return int(parts[0].split('(')[0].strip()) + int(parts[1].split('(')[0].strip())
        except ValueError:
            try:
                return int(value.split('+')[0].split('(')[0].strip())
            except ValueError:
                return None if default_none else np.nan

    # 处理括号和范围
    for sep in ['(', '~']:
        if sep in value:
            value = value.split(sep)[0].strip()

    try:
        return int(float(value))
    except ValueError:
        return None if default_none else np.nan


def get_row_type(row_num):
    """根据行号获取招式类型"""
    for start, end, type_key in ROW_TYPE_RANGES:
        if start <= row_num <= end:
            return type_key
    return None


def load_moves_from_csv(csv_path):
    """从CSV文件加载招式数据"""
    moves = []

    with open(csv_path, encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f)
        for row_num, row in enumerate(reader, start=1):
            input_name = row.get('input', '').strip()
            if not input_name:
                continue

            # 初始化招式类型标志
            type_key = get_row_type(row_num)
            # 根据类型设置标志
            is_normal = type_key in ('is_normal', 'is_jumping', 'is_command', 'is_target_combo')
            is_jumping = type_key == 'is_jumping'

            move = {
                'name': input_name,
                'startup': parse_frame_value(row.get('Startup')),
                'active': row.get('Active', '').strip() or None,
                'advantage_on_hit': parse_frame_value(row.get('Hit Adv')),
                'punish_advantage': parse_frame_value(row.get('Punish Adv')),
                'after_dr_onhit': parse_frame_value(row.get('After DR onHit')),
                'cancel': row.get('Cancel', '-').strip() or '-',
                'guard': row.get('Guard', '').strip(),
                'hitstun': parse_frame_value(row.get('Hitstun')),
                'is_normal': is_normal,
                'is_jumping': is_jumping,
                'is_command': type_key == 'is_command',
                'is_target_combo': type_key == 'is_target_combo',
                'is_throw': type_key == 'is_throw',
                'is_drive_system': type_key == 'is_drive_system',
                'is_special': type_key == 'is_special',
                'is_super': type_key == 'is_super',
                'is_ground_normal': is_normal and not is_jumping,
            }

            moves.append(move)

    return moves


def categorize_moves(moves):
    """对招式进行分类"""
    categories = {
        'normals': [], 'jumping': [], 'command_normals': [],
        'target_combos': [], 'specials': [], 'supers': [],
        'throws': [], 'drive_system': []
    }

    for m in moves:
        if m['is_throw']: categories['throws'].append(m)
        elif m['is_drive_system']: categories['drive_system'].append(m)
        elif m['is_super']: categories['supers'].append(m)
        elif m['is_special']: categories['specials'].append(m)
        elif m['is_target_combo']: categories['target_combos'].append(m)
        elif m['is_command']: categories['command_normals'].append(m)
        elif m['is_jumping']: categories['jumping'].append(m)
        elif m['is_normal']: categories['normals'].append(m)

    return categories


def create_variants(move, variant_types):
    """为单个招式创建变体列表"""
    base_name = move['name']
    base_adv = move['advantage_on_hit']
    base_hitstun = move.get('hitstun')
    variants = [{'move': move, 'suffix': '', 'adv': base_adv, 'hitstun': base_hitstun, 'variant': 'normal'}]

    # Counter: +2帧, hitstun 也 +2
    if 'counter' in variant_types:
        variants.append({'move': move, 'suffix': ' (Counter)', 'adv': base_adv + 2,
                         'hitstun': base_hitstun + 2 if base_hitstun is not None else None, 'variant': 'counter'})

    # Punish Counter: 使用 Punish Adv, hitstun 按有利帧差值增加
    if 'punish' in variant_types and move['punish_advantage'] is not None:
        punish_hitstun = base_hitstun
        if base_hitstun is not None and base_adv is not None:
            punish_hitstun = base_hitstun + (move['punish_advantage'] - base_adv)
        variants.append({'move': move, 'suffix': ' (Punish Counter)', 'adv': move['punish_advantage'],
                         'hitstun': punish_hitstun, 'variant': 'punish_counter'})

    # After Drive Rush
    if 'dr' in variant_types:
        dr_onhit = move['after_dr_onhit']
        # TC技如果After DR onHit为空，使用Hit Adv
        if dr_onhit is None and move['is_target_combo']:
            dr_onhit = base_adv
        if dr_onhit is not None:
            variants.append({'move': move, 'prefix': '(After drive rush) ', 'adv': dr_onhit,
                             'hitstun': base_hitstun, 'variant': 'after_drive_rush'})

    return variants


def generate_first_move_variants(moves):
    """生成起手招式变体"""
    result = []

    for move in moves:
        if move['name'] in FILTERED_FIRST_MOVES:
            continue

        # TC技：完整变体，但hitstun不受Counter/Punish/After DR影响
        if move['is_target_combo'] and move['advantage_on_hit'] is not None:
            base_name = move['name']
            base_adv = move['advantage_on_hit']
            base_hitstun = move.get('hitstun', None)
            dr_onhit = move['after_dr_onhit']
            if dr_onhit is None:
                dr_onhit = base_adv
            diff = move['punish_advantage'] - base_adv if move['punish_advantage'] is not None else None

            # normal
            result.append({**move, 'name': base_name, 'advantage_on_hit': base_adv, 'hitstun': base_hitstun, 'variant': 'normal'})
            # counter
            result.append({**move, 'name': base_name + ' (Counter)', 'advantage_on_hit': base_adv + 2, 'hitstun': base_hitstun, 'variant': 'counter'})
            # punish counter
            if diff is not None:
                result.append({**move, 'name': base_name + ' (Punish Counter)', 'advantage_on_hit': move['punish_advantage'], 'hitstun': base_hitstun, 'variant': 'punish_counter'})

            if dr_onhit is not None:
                # after drive rush
                result.append({**move, 'name': '(After drive rush) ' + base_name, 'advantage_on_hit': dr_onhit, 'hitstun': base_hitstun, 'variant': 'after_drive_rush'})
                # after drive rush + counter
                result.append({**move, 'name': '(After drive rush) ' + base_name + ' (Counter)', 'advantage_on_hit': dr_onhit + 2, 'hitstun': base_hitstun, 'variant': 'after_drive_rush_counter'})
                # after drive rush + punish counter
                if diff is not None:
                    result.append({**move, 'name': '(After drive rush) ' + base_name + ' (Punish Counter)', 'advantage_on_hit': dr_onhit + diff, 'hitstun': base_hitstun, 'variant': 'after_drive_rush_punish'})

        # 地面普通攻击（非TC）：完整变体
        elif move['is_ground_normal'] and move['advantage_on_hit'] is not None:
            base_name = move['name']
            base_adv = move['advantage_on_hit']
            base_hitstun = move.get('hitstun', None)
            dr_onhit = move['after_dr_onhit']
            diff = move['punish_advantage'] - base_adv if move['punish_advantage'] is not None else None

            # normal
            result.append({**move, 'name': base_name, 'advantage_on_hit': base_adv, 'hitstun': base_hitstun, 'variant': 'normal'})
            # counter
            result.append({**move, 'name': base_name + ' (Counter)', 'advantage_on_hit': base_adv + 2, 'hitstun': base_hitstun + 2 if base_hitstun is not None else None, 'variant': 'counter'})
            # punish counter
            if diff is not None:
                result.append({**move, 'name': base_name + ' (Punish Counter)', 'advantage_on_hit': move['punish_advantage'], 'hitstun': base_hitstun + diff if base_hitstun is not None else None, 'variant': 'punish_counter'})

            if dr_onhit is not None:
                # after drive rush
                result.append({**move, 'name': '(After drive rush) ' + base_name, 'advantage_on_hit': dr_onhit, 'hitstun': base_hitstun + 4 if base_hitstun is not None else None, 'variant': 'after_drive_rush'})
                # after drive rush + counter
                result.append({**move, 'name': '(After drive rush) ' + base_name + ' (Counter)', 'advantage_on_hit': dr_onhit + 2, 'hitstun': base_hitstun + 6 if base_hitstun is not None else None, 'variant': 'after_drive_rush_counter'})
                # after drive rush + punish counter
                if diff is not None:
                    result.append({**move, 'name': '(After drive rush) ' + base_name + ' (Punish Counter)', 'advantage_on_hit': dr_onhit + diff, 'hitstun': base_hitstun + diff + 4 if base_hitstun is not None else None, 'variant': 'after_drive_rush_punish'})

        # 跳跃攻击：原样 + Counter + Punish Counter
        elif move['is_jumping'] and move['advantage_on_hit'] is not None:
            variants = create_variants(move, ['counter', 'punish'])
            for v in variants:
                name = move['name'] + v.get('suffix', '')
                result.append({**move, 'name': name, 'advantage_on_hit': v['adv'], 'hitstun': v['hitstun'], 'variant': v['variant']})

        # 特殊技：不保留任何特殊技作为起手
        elif move['is_special'] and move['advantage_on_hit'] is not None:
            pass

    return result


def should_filter_connection(from_move, to_move, condition=''):
    """判断是否需要过滤掉这条连接"""
    cache_key = (from_move, to_move, condition)
    if cache_key in _filter_cache:
        return _filter_cache[cache_key]

    result = (False, None)

    # 过滤规则检查
    checks = [
        # (条件, 过滤原因)
        (from_move in FILTERED_MOVES or to_move in FILTERED_MOVES, "Drive System或Throw招式"),
        ('22K' in from_move or '22K' in to_move, "炸弹设置招式(22K/22KK)"),
        (from_move.startswith('3HP'), "3HP起手"),
        (from_move.startswith('(After drive rush) 3HP'), "Drive Rush后3HP起手"),
        (from_move.startswith('(After drive rush) j.'), "Drive Rush后跳跃攻击起手"),
        (from_move.startswith('j.') and to_move.startswith('j.') and not (from_move == 'j.HK' and to_move == 'j.LK'), "跳跃攻击互接（非j.HK->j.LK）"),
        (not from_move.startswith('j.') and to_move.startswith('j.'), "地面招式接跳跃攻击"),
        ('MPMK~66' in from_move or 'MPMK~66' in to_move, "包含MPMK~66(蓝防绿冲)"),
        (from_move.startswith('j.') and any(to_move.startswith(p) for p in DRIVE_SYSTEM_PREFIXES), "跳跃攻击接Drive System"),
        (to_move == '214214P' and condition == 'frame connect' and _move_advantage_cache.get(from_move, 999) < 30, "有利帧<30接SA2(非取消)"),
        (to_move == '236236K (ca)', "236236K (ca)不单独参与连接"),
        (to_move == 'MPMK or 66' and condition == 'frame connect', "绿冲取消已覆盖裸接"),
    ]

    for condition_met, reason in checks:
        if condition_met:
            result = (True, reason)
            break

    _filter_cache[cache_key] = result
    return result


def generate_cancel_connections(moves, categories):
    """生成取消连接"""
    connections = []
    special_names = [m['name'] for m in categories['specials']]
    super_names = [m['name'] for m in categories['supers']]

    for move in moves:
        cancel = move.get('cancel', '-')
        if cancel in ('-', 'TC'):
            continue

        cancel_types = cancel.split()
        move_name = move['name']

        source_hitstun = move.get('hitstun')
        cancel_window = SPECIAL_CANCEL_WINDOW.get(get_base_move_name(move_name), 1)

        def can_cancel_connect(target_startup):
            if source_hitstun is not None and target_startup is not None:
                return cancel_window + target_startup <= source_hitstun
            return True

        def can_sa_cancel_connect(sa_move):
            target_startup = sa_move.get('startup')
            # SA2 (214214P) 要求有利帧 >= 30
            if sa_move['name'] == '214214P':
                if source_hitstun is not None:
                    return source_hitstun >= 30
                return True
            # SA1/SA3 使用 cancel_window + startup <= hitstun
            return can_cancel_connect(target_startup)

        # 各种取消类型
        if 'Chn' in cancel_types:
            connections.extend((move_name, t, 'Chain Cancel') for t in CHAIN_CANCEL_MOVES)
        if 'Sp' in cancel_types:
            for sp_move in categories['specials']:
                target_startup = sp_move.get('startup')
                if sp_move['name'] in ('214K', '214KK') and target_startup is not None:
                    target_startup += 3
                if can_cancel_connect(target_startup):
                    connections.append((move_name, sp_move['name'], 'Special Cancel'))

        if 'SA' in cancel_types:
            for sa_move in categories['supers']:
                if can_sa_cancel_connect(sa_move):
                    connections.append((move_name, sa_move['name'], 'Super Art Cancel'))

        # SA1/SA2/SA3 单独处理（当没有SA时）
        if 'SA' not in cancel_types:
            for sa_type, sa_name in SA_MAPPING.items():
                if sa_type in cancel_types:
                    for sa_move in categories['supers']:
                        if sa_move['name'] == sa_name and can_sa_cancel_connect(sa_move):
                            connections.append((move_name, sa_name, 'Super Art Cancel'))

    # 绿冲取消：普通攻击且有取消属性，但排除特定招式
    for move in moves:
        if move['is_ground_normal'] and move['cancel'] != '-' and get_base_move_name(move['name']) not in DRIVE_RUSH_EXCLUDED_MOVES:
            conn = (move['name'], 'MPMK or 66', 'Drive Rush Cancel')
            if conn not in connections:
                connections.append(conn)

    return connections


def get_base_move_name(name):
    """获取基础招式名"""
    prefixes = ['(After drive rush) ']
    suffixes = [' (Counter)', ' (Punish Counter)']
    changed = True
    while changed:
        changed = False
        for prefix in prefixes:
            if name.startswith(prefix):
                name = name[len(prefix):]
                changed = True
        for suffix in suffixes:
            if name.endswith(suffix):
                name = name[:-len(suffix)]
                changed = True
    return name


def generate_frame_connections(first_moves, all_moves):
    """生成帧数连接（NumPy向量化处理）"""
    first_advantages = np.array([m['advantage_on_hit'] or np.nan for m in first_moves], dtype=np.float64)
    first_names = [m['name'] for m in first_moves]

    second_startups = np.array([m['startup'] or np.nan for m in all_moves], dtype=np.float64)
    second_names = [m['name'] for m in all_moves]

    valid_adv = ~np.isnan(first_advantages)
    valid_startup = ~np.isnan(second_startups)

    can_connect = valid_adv[:, None] & valid_startup[None, :] & (first_advantages[:, None] >= second_startups[None, :])
    from_indices, to_indices = np.where(can_connect)

    connections = []
    for i, j in zip(from_indices, to_indices):
        from_name, to_name = first_names[i], second_names[j]
        # 跳过链式取消招式之间的连接
        if get_base_move_name(from_name) in CHAIN_CANCEL_MOVES and get_base_move_name(to_name) in CHAIN_CANCEL_MOVES:
            continue
        connections.append((from_name, to_name, 'frame connect'))

    return connections


def main():
    csv_path = DATA_DIR / 'JP-data.csv'
    if not os.path.isfile(csv_path):
        print(f"错误：找不到文件 {csv_path}")
        return

    # 加载数据
    all_moves = load_moves_from_csv(csv_path)
    categories = categorize_moves(all_moves)
    print(f"加载了 {len(all_moves)} 个招式")
    print(f"普通攻击: {len(categories['normals'])}, 跳跃攻击: {len(categories['jumping'])}")
    print(f"特殊技: {len(categories['specials'])}, 超必杀: {len(categories['supers'])}")

    # 生成起手变体
    first_moves = generate_first_move_variants(all_moves)
    base_count = sum(1 for m in first_moves if m['variant'] == 'normal')
    print(f"\n基础起手: {base_count} 个")
    print(f"起手变体总数: {len(first_moves)} 个")

    # 填充缓存
    for move in all_moves + first_moves:
        _move_advantage_cache[move['name']] = move['advantage_on_hit']

    # 生成连接
    cancel_conns = generate_cancel_connections(all_moves, categories)

    # 给起手变体（Counter, Punish Counter, After Drive Rush）也添加绿冲取消和特殊取消
    variant_moves = [m for m in first_moves if m['variant'] in (
        'counter', 'punish_counter', 'after_drive_rush',
        'after_drive_rush_counter', 'after_drive_rush_punish'
    )]
    cancel_conns.extend(generate_cancel_connections(variant_moves, categories))

    # 去重（保持顺序）
    seen = set()
    unique_cancel_conns = []
    for conn in cancel_conns:
        if conn not in seen:
            seen.add(conn)
            unique_cancel_conns.append(conn)
    cancel_conns = unique_cancel_conns

    frame_conns = generate_frame_connections(first_moves, all_moves)
    all_conns = cancel_conns + frame_conns

    # 去重（保持顺序）
    seen = set()
    unique_conns = []
    for conn in all_conns:
        if conn not in seen:
            seen.add(conn)
            unique_conns.append(conn)
    all_conns = unique_conns

    # 构建查询集合
    special_names = set(m['name'] for m in categories['specials'])
    ground_normal_names = set(m['name'] for m in all_moves + first_moves if m.get('is_ground_normal'))
    knockdown_names = set()
    with open(csv_path, encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        for row in reader:
            name = row.get('input', '').strip()
            if name and row.get('Hit Adv', '').strip().startswith(('KD', 'HKD')):
                knockdown_names.add(name)

    # 过滤
    connecting_moves = []
    filter_reasons = {}
    for conn in all_conns:
        should_filter, reason = should_filter_connection(*conn)
        if should_filter:
            filter_reasons[reason] = filter_reasons.get(reason, 0) + 1
            continue
        # 过滤掉所有特殊技作为起手的连接
        if conn[0] in special_names:
            filter_reasons['特殊技起手'] = filter_reasons.get('特殊技起手', 0) + 1
            continue
        if get_base_move_name(conn[0]) == '6HK' and conn[1] in ground_normal_names:
            filter_reasons['6HK起手接普通拳脚'] = filter_reasons.get('6HK起手接普通拳脚', 0) + 1
            continue
        if get_base_move_name(conn[0]) == '6HK' and conn[1] in ('236LP', '214214P'):
            filter_reasons['6HK接不了236LP和214214P'] = filter_reasons.get('6HK接不了236LP和214214P', 0) + 1
            continue
        if conn[1] in ('214K', '214KK') and get_base_move_name(conn[0]) in knockdown_names:
            filter_reasons['KD/HKD接不了214K/214KK'] = filter_reasons.get('KD/HKD接不了214K/214KK', 0) + 1
            continue
        connecting_moves.append(conn)

    # 去重：如果同一 (from, to) 存在取消连接，则移除 frame connect 的裸接
    cancel_keys = set((c[0], c[1]) for c in connecting_moves if c[2] != 'frame connect')
    deduped_moves = []
    frame_connect_removed = 0
    for c in connecting_moves:
        if c[2] == 'frame connect' and (c[0], c[1]) in cancel_keys:
            frame_connect_removed += 1
            continue
        deduped_moves.append(c)
    connecting_moves = deduped_moves
    if frame_connect_removed > 0:
        filter_reasons['取消连接覆盖裸接'] = filter_reasons.get('取消连接覆盖裸接', 0) + frame_connect_removed

    move_info = {m['name']: m for m in all_moves + first_moves}

    def calculate_output_startup(from_name):
        base_name = get_base_move_name(from_name)
        m = move_info.get(base_name)
        if not m:
            return '-'
        startup = m.get('startup')
        if startup is None:
            return '-'
        if from_name.startswith('(After drive rush) '):
            return startup + 16
        if m.get('is_jumping'):
            if 'LP' in base_name:
                return startup + 29
            elif 'MP' in base_name:
                return startup + 28
            elif 'HP' in base_name:
                return startup + 27
            elif 'LK' in base_name:
                return startup + 24
            elif 'MK' in base_name:
                return startup + 28
            elif 'HK' in base_name:
                return startup + 22
        return startup

    def calculate_output_hit_adv(to_name):
        base_name = get_base_move_name(to_name)
        m = move_info.get(base_name)
        if m and m.get('advantage_on_hit') is not None:
            return m['advantage_on_hit']
        return '-'

    def format_row(c):
        return f"{c[0]},{c[1]},{calculate_output_startup(c[0])},{calculate_output_hit_adv(c[1])},{c[2]},-"

    # 分离 counter / punish counter 变体（包括 After drive rush 后的）
    counter_moves = sorted([c for c in connecting_moves if ' (Counter)' in c[0] or ' (Punish Counter)' in c[0]])

    # 普通起手 = 非 counter/punish
    normal_moves = sorted([c for c in connecting_moves if c not in counter_moves])

    # 处理 JP-special-connect.csv 的合并逻辑
    special_connect_path = DATA_DIR / 'JP-special-connect.csv'
    special_moves_data = {}
    special_only_moves = []
    if os.path.isfile(special_connect_path):
        with open(special_connect_path, 'r', encoding='utf-8') as src:
            reader = csv.DictReader(src)
            for row in reader:
                key = (row['From'], row['To'], row['startup'], row['Hit Adv'], row['Conditions'])
                special_moves_data[key] = row['Position']

    # 处理 normal_moves：更新 position 或移除
    final_normal_moves = []
    for c in normal_moves:
        key = (c[0], c[1], str(calculate_output_startup(c[0])), str(calculate_output_hit_adv(c[1])), c[2])
        if key in special_moves_data:
            sp_position = special_moves_data[key]
            if sp_position == 'cant connect':
                # 标记为不成立，跳过（不加入最终列表）
                continue
            elif sp_position not in ('-', ''):
                # 更新 position
                final_normal_moves.append((c[0], c[1], calculate_output_startup(c[0]), calculate_output_hit_adv(c[1]), c[2], sp_position))
            else:
                # position 是 -，保持原样
                final_normal_moves.append((c[0], c[1], calculate_output_startup(c[0]), calculate_output_hit_adv(c[1]), c[2], '-'))
        else:
            # 没有 special 标记，保持原样
            final_normal_moves.append((c[0], c[1], calculate_output_startup(c[0]), calculate_output_hit_adv(c[1]), c[2], '-'))

    # 找出只在 special_moves 中存在的记录（排除 cant connect）
    normal_keys = {(c[0], c[1], str(c[2]), str(c[3]), c[4]) for c in final_normal_moves}
    for key, position in special_moves_data.items():
        if key not in normal_keys and position != 'cant connect':
            # 这条记录只在 special 中存在，且不是 cant connect，需要追加
            special_only_moves.append((key[0], key[1], key[2], key[3], key[4], position))

    # 输出普通起手
    output_path = DATA_DIR / 'JP-generated_connecting_moves.csv'

    def format_final_row(c):
        return f"{c[0]},{c[1]},{c[2]},{c[3]},{c[4]},{c[5]}"

    with open(output_path, 'w', encoding='utf-8') as f:
        f.write('From,To,startup,Hit Adv,Conditions,Position\n')
        # 合并并排序
        all_moves = final_normal_moves + special_only_moves
        all_moves.sort(key=lambda x: x[0])
        f.write('\n'.join(format_final_row(c) for c in all_moves))

    # 输出 counter / punish counter 起手
    counter_output_path = DATA_DIR / 'JP-generated_connecting_from_counter_moves.csv'
    with open(counter_output_path, 'w', encoding='utf-8') as f:
        f.write('From,To,startup,Hit Adv,Conditions,Position\n')
        f.write('\n'.join(format_row(c) for c in counter_moves))

    # 计算 special 合并统计
    cant_connect_filtered = sum(1 for c in normal_moves
                                 if (c[0], c[1], str(calculate_output_startup(c[0])),
                                     str(calculate_output_hit_adv(c[1])), c[2]) in special_moves_data
                                 and special_moves_data[(c[0], c[1], str(calculate_output_startup(c[0])),
                                                         str(calculate_output_hit_adv(c[1])), c[2])] == 'cant connect')

    print(f"\n========== 生成统计 ==========")
    print(f"帧数连接数: {len(frame_conns)}")
    print(f"取消连接数: {len(cancel_conns)}")
    print(f"总连接数: {len(all_conns)}")
    print(f"过滤连接数: {sum(filter_reasons.values())}")
    print(f"保留连接数: {len(connecting_moves)}")
    print(f"  - 普通起手 (原始): {len(normal_moves)}")
    print(f"    - cant connect 过滤: {cant_connect_filtered}")
    print(f"    - 最终普通起手: {len(final_normal_moves)}")
    print(f"  - 从 special 新增: {len(special_only_moves)}")
    print(f"  - 总输出: {len(final_normal_moves) + len(special_only_moves)}")
    print(f"  - Counter/Punish起手: {len(counter_moves)}")
    print(f"\n过滤原因统计:")
    for reason, count in sorted(filter_reasons.items(), key=lambda x: -x[1]):
        print(f"  - {reason}: {count}")
    print(f"\n输出文件: {output_path}, {counter_output_path}")


if __name__ == '__main__':
    main()

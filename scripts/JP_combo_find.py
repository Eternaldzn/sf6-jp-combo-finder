#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
JP Combo Finder (A* + Beam Search)
基于用户输入的实时条件，搜索 JP 最优连段。
"""

import csv
import re
import heapq
import copy
import math
from typing import List, Dict, Tuple, Set, Optional, Union
from dataclasses import dataclass, field
from types import SimpleNamespace
from datetime import datetime
from pathlib import Path

DATA_DIR = Path(__file__).parent.parent / "data"

# ========== 工具函数（与 generate_combos_optimized 对齐） ==========
def parse_frame_value(frame_str):
    if not frame_str or frame_str == '-':
        return None
    s = str(frame_str).strip()
    if '(' in s and ')' in s:
        s = s.split('(')[0].strip()
    if ',' in s:
        nums = re.findall(r'\d+', s)
        if nums:
            return sum(int(n) for n in nums)
    if '+' in s:
        parts = s.split('+')
        total = 0
        for p in parts:
            try:
                total += int(p.strip())
            except ValueError:
                pass
        return total if total > 0 else None
    try:
        return int(s)
    except ValueError:
        nums = re.findall(r'\d+', s)
        if nums:
            return int(nums[0])
        return None


def parse_damage(damage_str, move_name='', in_air_juggle=False, hit_index=0, max_hits=None):
    if not damage_str or damage_str == '-':
        return 0
    s = str(damage_str).strip()

    if move_name == '236PP' and '2nd:' in s:
        if not in_air_juggle:
            match = re.search(r'(\d+),(\d+)\(2nd:\s*(\d+)\)', s)
            if match:
                return int(match.group(1)) + int(match.group(2))
        else:
            match = re.search(r'2nd:\s*(\d+)', s)
            if match:
                return int(match.group(1))

    if in_air_juggle and move_name in {'236LP', '236MP'}:
        if ',' in s and '(' not in s:
            parts = s.split(',')
            if len(parts) == 2:
                num_match = re.search(r'(\d+)', parts[1])
                if num_match:
                    return int(num_match.group(1))

    # 处理 xN 乘法格式（如 500x4），忽略空格
    x_match = re.match(r'(\d+)\s*x\s*(\d+)', s.replace(' ', ''))
    if x_match:
        try:
            base_dmg = int(x_match.group(1))
            hit_count = int(x_match.group(2))
            if max_hits is not None:
                hit_count = min(hit_count, max_hits)
            return base_dmg * hit_count
        except ValueError:
            pass

    # 处理逗号分隔的多段伤害（如 400,800 或 400,1600 (2000)）
    if ',' in s:
        parts = s.split(',')
        total = 0
        for i, p in enumerate(parts):
            if max_hits is not None and i >= max_hits:
                break
            p = p.strip()
            num_match = re.match(r'(\d+)', p)
            if num_match:
                total += int(num_match.group(1))
        return total

    try:
        return int(s)
    except ValueError:
        match = re.search(r'(\d+)', s)
        return int(match.group(1)) if match else 0


def clean_move_name(move: str) -> str:
    """去除 (After drive rush) 前缀，并取 '-' 分割后的第一段（用于 ~ 除外的情况）。"""
    return move.replace('(After drive rush) ', '').split('-')[0]


def calculate_scaling(hit_idx, is_light_starter, dr_penalty_active, starter_offset, is_sa_cancel, move_name):
    scaling = get_scaling(hit_idx, is_light_starter, dr_penalty_active, starter_offset)
    if is_sa_cancel and move_name in SUPER_ART_COSTS:
        scaling = max(0.1, scaling - 0.1)
    if move_name in SA_MIN_SCALING:
        scaling = max(scaling, SA_MIN_SCALING[move_name])
    return scaling


# ========== 资源配置 ==========
DRIVE_COSTS = {
    'MPMK~66': 1,
    'MPMK or 66': 3,
    '22PP': 2,
    '214PP': 2,
    '236PP': 2,
    '236KK': 2,
    '22KK': 2,
}

SUPER_ART_COSTS = {
    '236236P': 1,
    '214214P': 2,
    '236236K': 3,
}

CANCEL_WINDOW = {
    '2MP': (1, 1),
    '5HP': (2, 0),
    '5LP': (3, 0),
    '5LK': (3, 0),
    '5MK': (1, 1),
    '5HK~HP': (3, 0),
    '2HP': (2, 0),
    '4MP': (2, 0),
    '4MP~MP': (2, 0),
    '6HK': (5, 0),
}

DRIVE_RUSH_LAG = 8

TELEPORT_JUMP_FRAMES = {
    'j.LP': (4, 5),
    'j.HP': (4, 3),
    'j.LK': (4, 6),
    'j.MK': (4, 5),
    'j.HK': (4, 1),
}

PORTAL_AUTO_SPIKE_MOVES = {
    False: '214P(a)',
    True: '214PP(a)',
}
PORTAL_MANUAL_SPIKE_MOVES = {
    False: '214P~214HP',
    True: '214PP~214HP',
}
PORTAL_SPIKE_MOVES = PORTAL_MANUAL_SPIKE_MOVES

PORTAL_SETTER_MOVES = {'214P', '214PP'}
PORTAL_TELEPORT_MOVES = {'214P~214LP/MP'}

SPIKE_HIT_ADV = {
    '214P(a)': 58,
    '214PP(a)': 92,
    '214P~214HP': 58,
    '214PP~214HP': 92,
}
SPIKE_DAMAGE_BASE = {
    '214P(a)': '214P',
    '214PP(a)': '214PP',
}
EXCLUDED_AFTER_SPIKE = {'214K', '214KK', '2HK'}

# 招式命中后的浮空时间（用于判断 portal auto-spike 能否接上）
MOVE_AIR_TIME = {
    '5HP': 8,
    '6HK': 5,
    '22P': 10,
    '22PP': 20,
    '236LP': 8,
    '236MP': 10,
    '236HP': 34,
    '236PP': 22,
    '236LK': 5,
    '236MK': 6,
    '236HK': 4,
    '236KK': 33,
}

CHAIN_CANCEL_MOVES = {'5LP', '2LP', '2LK'}
CHAIN_CANCEL_LIMITS = {
    '2MP': {'5LK': 1, '2LP': 1, '2LK': 1, '5LP': 2},
    '2MK': {'5LK': 1, '2LK': 1, '5LP': 1, '2LP': 1},
    '5HK': {'5LK': 1, '2LK': 1, '5LP': 1, '2LP': 1},
    '(After drive rush) 2MP': {'5LK': 1, '5LP': 2, '2LP': 2, '2LK': 2},
    '(After drive rush) 5MK': {'5LK': 1, '2LK': 1, '2LP': 1, '5LP': 2},
    '(After drive rush) 2MK': {'5LK': 1, '5LP': 2, '2LP': 2, '2LK': 2},
    '(After drive rush) 5HP': {'5LK': 1, '5LP': 2, '2LP': 2, '2LK': 2},
    '(After drive rush) 5HK': {'5LK': 1, '2LP': 1, '5LP': 2, '2LK': 2},
    '(After drive rush) 2HP': {'5LK': 1, '2LP': 2},
}

LIMITED_236P = {'236LP', '236MP', '236PP'}
STRIBOG_MOVES = {'236KK', '236LK', '236MK', '236HK'}

SCALING_TABLE = {
    0: 1.0, 1: 1.0, 2: 0.8, 3: 0.7, 4: 0.6,
    5: 0.5, 6: 0.4, 7: 0.3, 8: 0.2, 9: 0.1,
}
SCALING_TABLE_LIGHT_STARTER = {
    0: 1.0, 1: 0.8, 2: 0.7, 3: 0.6, 4: 0.5,
    5: 0.4, 6: 0.3, 7: 0.2, 8: 0.1, 9: 0.1,
}
SA_MIN_SCALING = {
    '236236P': 0.3,
    '214214P': 0.4,
    '236236K': 0.5,
}
LIGHT_STARTERS = {'5LP', '2LP', '5LK', '2LK', '2MK'}

# 预计算全局最高原始伤害（启发式用）
_GLOBAL_MAX_RAW_DAMAGE = 0


@dataclass
class PortalState:
    active: bool = False
    is_od: bool = False
    frames_remaining: int = 0
    setup_complete: bool = False

    def set_portal(self, is_od: bool) -> None:
        self.active = True
        self.is_od = is_od
        self.frames_remaining = 70 if is_od else 100
        self.setup_complete = False

    def tick(self, frames: int) -> Tuple[bool, int]:
        if not self.active:
            return False, 0
        setup_frames = 40 if self.is_od else 50
        elapsed = (70 if self.is_od else 100) - self.frames_remaining
        if not self.setup_complete and elapsed >= setup_frames:
            self.setup_complete = True
        old_remaining = self.frames_remaining
        self.frames_remaining = max(0, self.frames_remaining - frames)
        if self.frames_remaining == 0 and old_remaining > 0:
            return True, old_remaining
        return False, 0

    def can_use(self) -> bool:
        return self.active and self.setup_complete and self.frames_remaining > 0

    def clear(self) -> None:
        self.active = False
        self.is_od = False
        self.frames_remaining = 0
        self.setup_complete = False


# ========== 数据加载 ==========
def parse_juggle_list(s: str) -> List[int]:
    if not s or s == '-':
        return [0]
    parts = [p.strip() for p in str(s).split(',')]
    result = []
    for p in parts:
        try:
            result.append(int(p))
        except ValueError:
            result.append(0)
    return result if result else [0]


def load_moves(csv_path: Union[str, Path]) -> Dict:
    moves = {}
    with open(csv_path, 'r', encoding='utf-8') as f:
        reader = csv.reader(f)
        next(reader)
        for row in reader:
            if len(row) < 2:
                continue
            input_name = row[0]
            cancel_col = row[9] if len(row) > 9 else ''
            hit_adv_raw = row[6] if len(row) > 6 else '-'
            if 'KD' in hit_adv_raw or 'HKD' in hit_adv_raw:
                hit_adv_parsed = None
            else:
                hit_adv_parsed = parse_frame_value(hit_adv_raw)
            moves[input_name] = {
                'input': input_name,
                'damage': row[1],
                'startup': parse_frame_value(row[2]),
                'active': parse_frame_value(row[3]),
                'recovery': parse_frame_value(row[4]),
                'total_frames': parse_frame_value(row[5] if len(row) > 5 else '-'),
                'hit_adv': hit_adv_parsed,
                'hit_adv_raw': hit_adv_raw,
                'hitstun': parse_frame_value(row[19] if len(row) > 19 else '-'),
                'hitstop': parse_frame_value(row[21] if len(row) > 21 else '-'),
                'cancel': cancel_col,
                'is_normal': 'Chn' in cancel_col or 'Sp' in cancel_col,
                'js': parse_juggle_list(row[31] if len(row) > 31 else '0'),
                'ji': parse_juggle_list(row[32] if len(row) > 32 else '0'),
                'jl': parse_juggle_list(row[33] if len(row) > 33 else '0'),
            }
    return moves


def _multiply_damage(damage_str: str, factor: float = 1.2) -> str:
    try:
        return str(int(float(damage_str) * factor))
    except (ValueError, TypeError):
        return damage_str


def augment_counter_moves(moves: Dict, punish_map: Dict[str, int]) -> None:
    """为支持 Counter / Punish Counter 起手，自动生成分支变体并注入 moves 字典。"""
    originals = list(moves.items())
    for name, data in originals:
        hit_adv = data.get('hit_adv')
        if hit_adv is None:
            continue
        if name.startswith('(After drive rush)') or name.startswith('214P') or name.startswith('214PP'):
            continue
        # Counter: hit_adv + 2, damage * 1.2
        counter_name = name + ' (Counter)'
        if counter_name not in moves:
            counter_data = dict(data)
            counter_data['input'] = counter_name
            counter_data['hit_adv'] = hit_adv + 2
            counter_data['damage'] = _multiply_damage(data.get('damage', '-'), 1.2)
            moves[counter_name] = counter_data
        # Punish Counter: 使用 punish_map 中的数值, damage * 1.2
        punish_adv = punish_map.get(name)
        if punish_adv is not None:
            pc_name = name + ' (Punish Counter)'
            if pc_name not in moves:
                pc_data = dict(data)
                pc_data['input'] = pc_name
                pc_data['hit_adv'] = punish_adv
                pc_data['damage'] = _multiply_damage(data.get('damage', '-'), 1.2)
                moves[pc_name] = pc_data


def _load_punish_adv_map(csv_path: Union[str, Path]) -> Dict[str, int]:
    """返回招式名 -> Punish Adv 数值 的映射。"""
    punish_map = {}
    with open(csv_path, 'r', encoding='utf-8') as f:
        reader = csv.reader(f)
        next(reader)
        for row in reader:
            if len(row) < 2:
                continue
            input_name = row[0]
            punish_adv_raw = row[13] if len(row) > 13 else '-'
            punish_map[input_name] = parse_frame_value(punish_adv_raw)
    return punish_map


def load_connections(csv_path: Union[str, Path]) -> Dict:
    from_to = {}
    with open(csv_path, 'r', encoding='utf-8') as f:
        reader = csv.reader(f)
        next(reader)
        seen = set()
        for row in reader:
            if not row or not row[0].strip():
                continue
            key = (row[0], row[1])
            if key in seen:
                continue
            seen.add(key)
            from_move = row[0]
            to_move = row[1]
            startup = row[2] if len(row) > 2 else None
            hit_adv = row[3] if len(row) > 3 else None
            conditions = row[4] if len(row) > 4 else ''
            position = row[5] if len(row) > 5 else '-'
            if from_move not in from_to:
                from_to[from_move] = []
            from_to[from_move].append((to_move, startup, hit_adv, conditions, position))
    return from_to


# ========== 核心逻辑函数 ==========
def get_drive_cost(move: str) -> int:
    return DRIVE_COSTS.get(clean_move_name(move), 0)


def get_super_cost(move: str) -> int:
    return SUPER_ART_COSTS.get(clean_move_name(move), 0)


def calculate_move_total_frames(move_name: str, moves: Dict, juggle_count: int = 0) -> int:
    base = move_name.replace('(After drive rush) ', '').replace(' (Counter)', '').replace(' (Punish Counter)', '')

    # Handle compound target-combo keys like "6HK-236HP" by splitting on '-' and summing components
    if '-' in base and '~' not in base:
        parts = base.split('-')
        total = 0
        for part in parts:
            part_frames = calculate_move_total_frames(part, moves, juggle_count)
            if part_frames == 0:
                return 0  # If any part is unknown, return 0 (unknown)
            total += part_frames
        return total

    move_data = moves.get(base, {})
    if not move_data:
        return 0
    total = move_data.get('total_frames')
    if total is not None and total > 0:
        frames = total
    else:
        startup = move_data.get('startup', 0) or 0
        active = move_data.get('active', 0) or 0
        recovery = move_data.get('recovery', 0) or 0
        if '~' in move_name and '214' in move_name:
            frames = startup + active
        else:
            frames = startup + active + recovery

    # 计算 hitstop
    hitstop = 0
    if base.startswith('214') or base in {'236LK', '236MK', '236HK', '236KK'}:
        hitstop = 0  # 214P 系列和 236LK/MK/HK/KK 永远无 hitstop
    elif base in {'236LP', '236MP', '236PP'}:
        hitstop = 0 if juggle_count > 0 else 13
    else:
        raw_hitstop = move_data.get('hitstop', 0) or 0
        if raw_hitstop > 0:
            hitstop = raw_hitstop

    return frames + hitstop


JUGGLE_STARTERS = {'6HK', '22P', '22PP', '236LP', '236MP', '236HP', '236PP', '236LK', '236KK'}


def get_move_full_frames(move_name: str, moves: Dict, juggle_count: int = 0) -> int:
    """计算招式在 combo 中实际占用的完整帧数（含 hitstop 和浮空帧数）。"""
    base = clean_move_name(move_name)

    if base in {'MPMK or 66', 'MPMK~66'}:
        return DRIVE_RUSH_LAG

    # Compound target-combo 递归求和
    if '-' in base and '~' not in base:
        parts = base.split('-')
        total = 0
        for part in parts:
            part_frames = get_move_full_frames(part, moves, juggle_count)
            if part_frames == 0:
                return 0
            total += part_frames
        return total

    move_data = moves.get(base, {})
    if not move_data:
        return 0

    total = move_data.get('total_frames')
    if total is not None and total > 0:
        frames = total
    else:
        startup = move_data.get('startup', 0) or 0
        active = move_data.get('active', 0) or 0
        recovery = move_data.get('recovery', 0) or 0
        frames = startup + active + recovery

    # hitstop
    hitstop = 0
    if base.startswith('214') or base in {'236LK', '236MK', '236HK', '236KK'}:
        hitstop = 0
    elif base in {'236LP', '236MP', '236PP'}:
        hitstop = 0 if juggle_count > 0 else 13
    else:
        raw_hitstop = move_data.get('hitstop', 0) or 0
        if raw_hitstop > 0:
            hitstop = raw_hitstop

    frames += hitstop

    # 浮空帧数：已经在空连中，或是能启动空连的招式
    if juggle_count > 0 or base in JUGGLE_STARTERS:
        air_time = MOVE_AIR_TIME.get(base, 0)
        frames += air_time

    return frames


def get_move_cancel_frames(move_name: str, moves: Dict) -> int:
    """计算招式作为 cancel 源时实际消耗的帧数（只算 startup + hitstop）。"""
    base = clean_move_name(move_name)

    if '-' in base and '~' not in base:
        first_part = base.split('-')[0]
        return get_move_cancel_frames(first_part, moves)

    move_data = moves.get(base, {})
    if not move_data:
        return 0

    startup = move_data.get('startup', 0) or 0

    # hitstop（cancel 时通常不在空连中）
    hitstop = 0
    if base.startswith('214') or base in {'236LK', '236MK', '236HK', '236KK'}:
        hitstop = 0
    elif base in {'236LP', '236MP', '236PP'}:
        hitstop = 13
    else:
        raw_hitstop = move_data.get('hitstop', 0) or 0
        if raw_hitstop > 0:
            hitstop = raw_hitstop

    return startup + hitstop


def can_connect(last_move: str, move_info: Tuple, current_position: str) -> Tuple[bool, str]:
    _, startup_str, hit_adv_str, conditions, position = move_info
    if current_position != '-':
        if current_position == 'board edge' and position == 'in the board':
            return False, current_position
        if current_position == 'in the board' and position == 'board edge':
            return False, current_position
    new_position = position if position != '-' else current_position
    if 'Cancel' not in conditions:
        startup = parse_frame_value(startup_str)
        hit_adv = parse_frame_value(hit_adv_str)
        if hit_adv is not None and startup is not None:
            if hit_adv < startup:
                return False, current_position
    return True, new_position


def get_scaling(hit_index: int, is_light_starter: bool, has_mid_combo_dr: bool, starter_offset: int = 0) -> float:
    effective_index = hit_index + starter_offset
    if is_light_starter:
        base = SCALING_TABLE_LIGHT_STARTER.get(min(effective_index, 9), 0.1)
    else:
        base = SCALING_TABLE.get(min(effective_index, 9), 0.1)
    if has_mid_combo_dr:
        base = math.floor(base * 85) / 100.0
    return max(0.1, base)


def _process_single_move(move_name: str, move_data: Dict, juggle_count: int, moves: Dict, is_dr_variant: bool = False) -> Tuple[bool, int]:
    if move_name == '6HK':
        jl_first = move_data.get('jl', [0])[0] if move_data.get('jl') else 0
        if juggle_count > 0 and juggle_count > jl_first and jl_first > 0:
            return False, juggle_count
        return True, juggle_count + 1

    js_list = move_data.get('js', [0])
    ji_list = move_data.get('ji', [0])
    jl_list = move_data.get('jl', [0])
    max_len = max(len(js_list), len(ji_list), len(jl_list))
    while len(js_list) < max_len:
        js_list.append(js_list[-1] if js_list else 0)
    while len(ji_list) < max_len:
        ji_list.append(ji_list[-1] if ji_list else 0)
    while len(jl_list) < max_len:
        jl_list.append(jl_list[-1] if jl_list else 0)

    current_count = juggle_count
    is_active = juggle_count > 0
    hit_started = False

    for i in range(max_len):
        js = js_list[i]
        ji = ji_list[i]
        jl = jl_list[i]
        if is_active and not hit_started and (jl == 0 or current_count > jl):
            continue
        hit_started = True
        if is_active and (jl == 0 or current_count > jl):
            return False, juggle_count
        if is_dr_variant:
            continue
        if js > 0:
            if not is_active:
                if move_name in JUGGLE_STARTERS:
                    current_count = js
                    is_active = True
            else:
                current_count += ji if ji > 0 else js
    if not hit_started:
        return False, juggle_count
    return True, current_count


def process_move_juggle(move: str, juggle_count: int, moves: Dict) -> Tuple[bool, int]:
    if move in {'MPMK or 66', 'MPMK~66'}:
        return True, juggle_count
    adr_prefix = ''
    move_clean = move
    is_after_drive_rush = move.startswith('(After drive rush) ')
    if is_after_drive_rush:
        adr_prefix = '(After drive rush) '
        move_clean = move[len('(After drive rush) '):]
    is_derivative = '-' in move_clean and '~' not in move_clean
    current_count = juggle_count
    if is_derivative:
        parts = move_clean.split('-')
        if len(parts) == 2:
            base_move, deriv_move = parts[0], parts[1]
            base_data = moves.get(base_move)
            if base_data:
                can_hit, current_count = _process_single_move(base_move, base_data, current_count, moves, is_after_drive_rush)
                if not can_hit:
                    return False, juggle_count
            deriv_data = moves.get(deriv_move)
            if deriv_data:
                can_hit, current_count = _process_single_move(deriv_move, deriv_data, current_count, moves, is_after_drive_rush)
                if not can_hit:
                    return False, juggle_count
            return True, current_count
    move_data = moves.get(move_clean)
    if not move_data:
        return True, current_count
    return _process_single_move(move_clean, move_data, current_count, moves, is_after_drive_rush)


def can_use_chain_cancel(combo: List[str], next_move: str) -> bool:
    if next_move not in CHAIN_CANCEL_MOVES:
        return True
    consecutive = 0
    for m in reversed(combo):
        if m in CHAIN_CANCEL_MOVES:
            consecutive += 1
        else:
            break
    if consecutive >= 3:
        return False
    trigger = None
    for m in reversed(combo):
        if m not in CHAIN_CANCEL_MOVES:
            trigger = m
            break
    if trigger and trigger in CHAIN_CANCEL_LIMITS:
        limits = CHAIN_CANCEL_LIMITS[trigger]
        if next_move in limits:
            count = sum(1 for m in combo[combo.index(trigger)+1:] if m == next_move)
            return count < limits[next_move]
    return True


def validate_236P_to_22P(combo: List[str], next_move: str) -> bool:
    if next_move not in {'236LP', '236MP', '236HP', '236PP'}:
        return True
    if len(combo) < 2:
        return True
    last = combo[-1]
    if last not in {'22P', '22PP'}:
        return True
    prev = combo[-2]
    if prev not in {'236LP', '236MP', '236HP', '236PP'}:
        return True
    if prev == '236HP' and last == '22PP' and next_move in {'236LP', '236MP'}:
        return True
    if prev == '236PP' and last == '22PP' and next_move == '236LP':
        return True
    return False


# =============================================================================
# evaluate_combo：计算伤害并返回指标（已根据用户反馈修正逻辑）
# =============================================================================


def _is_236p_starter(combo: List[str], move_index: int) -> bool:
    """236P系列只有在起手（combo[0]）或紧跟绿冲时才算起手，能打两段"""
    if move_index == 0:
        return True
    return clean_move_name(combo[move_index - 1]).startswith('MPMK')


def _evaluate_move_segment(seg_name: str, seg_data: Dict, combo: List[str], move_index: int,
                           is_active: bool, juggle_count: int, hit_idx: int,
                           is_light_starter: bool, dr_penalty_active: bool, starter_offset: int,
                           is_sa_cancel: bool, skip_juggle_update: bool = False) -> Tuple[int, int, int, bool]:
    """计算单段招式的伤害并更新 juggle 状态。返回 (added_damage, new_hit_idx, new_juggle_count, new_is_active)。"""
    if not seg_data:
        return 0, hit_idx, juggle_count, is_active

    if seg_name == '6HK':
        jl_first = seg_data.get('jl', [0])[0] if seg_data.get('jl') else 0
        if is_active and jl_first > 0 and juggle_count > jl_first:
            return 0, hit_idx, juggle_count, is_active
        total_dmg = parse_damage(seg_data['damage'], seg_name, in_air_juggle=is_active)
        scaling = calculate_scaling(hit_idx, is_light_starter, dr_penalty_active, starter_offset, is_sa_cancel, seg_name)
        return round(total_dmg * scaling), hit_idx + 1, juggle_count + 1, True

    is_236p = seg_name in {'236LP', '236MP', '236HP', '236PP'}
    starter_236p = _is_236p_starter(combo, move_index) if is_236p else True
    if is_236p and not starter_236p:
        js_src = seg_data.get('js', [0])[1:] if len(seg_data.get('js', [0])) > 1 else [0]
        ji_src = seg_data.get('ji', [0])[1:] if len(seg_data.get('ji', [0])) > 1 else [0]
        jl_src = seg_data.get('jl', [0])[1:] if len(seg_data.get('jl', [0])) > 1 else [0]
        total_dmg = parse_damage(seg_data['damage'], seg_name, in_air_juggle=True)
    else:
        js_src = seg_data.get('js', [0])
        ji_src = seg_data.get('ji', [0])
        jl_src = seg_data.get('jl', [0])
        total_dmg = None

    max_len = max(len(js_src), len(ji_src), len(jl_src))
    hits_landed = 0
    temp_count = juggle_count
    temp_active = is_active

    if seg_name == '236KK' and not is_active:
        hits_landed = max_len
        temp_count = ji_src[1] if len(ji_src) > 1 else (ji_src[0] if ji_src else 0)
        temp_active = True
    else:
        for j in range(max_len):
            js = js_src[j] if j < len(js_src) else js_src[-1]
            ji = ji_src[j] if j < len(ji_src) else ji_src[-1]
            jl = jl_src[j] if j < len(jl_src) else jl_src[-1]
            if temp_active and (jl == 0 or temp_count > jl):
                continue
            hits_landed += 1
            if skip_juggle_update:
                continue
            if not temp_active and js > 0:
                if seg_name in JUGGLE_STARTERS or (is_236p and not starter_236p):
                    temp_count = js
                    temp_active = True
            elif temp_active:
                temp_count += ji if ji > 0 else js

    if hits_landed > 0:
        if total_dmg is None:
            total_dmg = parse_damage(seg_data['damage'], seg_name, in_air_juggle=is_active, max_hits=hits_landed)
        scaling = calculate_scaling(hit_idx, is_light_starter, dr_penalty_active, starter_offset, is_sa_cancel, seg_name)
        return round(total_dmg * scaling), hit_idx + 1, temp_count, temp_active

    return 0, hit_idx, juggle_count, is_active


def evaluate_combo(combo: List[str], moves: Dict, from_to: Dict):
    """返回 (total_damage, next_hit_index, juggle_count, is_active, is_light_starter, has_mid_combo_dr, starter_offset)"""
    if not combo:
        return 0, 0, 0, False, False, False, 0

    first_move = clean_move_name(combo[0])
    is_light_starter = first_move in LIGHT_STARTERS
    starter_offset = 1 if first_move in {'5HP', '5HK~HP', '22PP'} else 0
    has_mid_combo_dr = any(combo[i] in {'MPMK or 66', 'MPMK~66'} for i in range(1, len(combo)))

    total = 0
    hit_idx = 0
    juggle_count = 0
    is_active = False
    dr_penalty_active = False

    for i, move in enumerate(combo):
        if move in {'MPMK or 66', 'MPMK~66'}:
            dr_penalty_active = True
            continue

        move_clean = move.replace('(After drive rush) ', '')
        is_dr_variant = move.startswith('(After drive rush) ')
        is_derivative = '-' in move_clean and '~' not in move_clean

        is_sa_cancel = False
        if i > 0:
            prev_move = combo[i - 1]
            for conn in from_to.get(prev_move, []):
                if conn[0] == move and conn[3] == 'Super Art Cancel':
                    is_sa_cancel = True
                    break
            # 5HP 在空连（juggle）状态下接 SA 不触发额外 scaling 惩罚
            if is_active and clean_move_name(prev_move) == '5HP':
                is_sa_cancel = False

        if is_derivative:
            parts = move_clean.split('-')
            if len(parts) == 2:
                base_move, deriv_move = parts[0], parts[1]
                segments = [(base_move, moves.get(base_move, {})), (deriv_move, moves.get(deriv_move, {}))]
                for seg_idx, (seg_name, seg_data) in enumerate(segments):
                    skip_juggle = is_dr_variant and seg_idx == 0
                    dmg, hit_idx, juggle_count, is_active = _evaluate_move_segment(
                        seg_name, seg_data, combo, i, is_active, juggle_count, hit_idx,
                        is_light_starter, dr_penalty_active, starter_offset, is_sa_cancel, skip_juggle
                    )
                    total += dmg
            continue

        base = move_clean.split('-')[0]
        move_data = moves.get(base)
        if not move_data:
            continue

        dmg, hit_idx, juggle_count, is_active = _evaluate_move_segment(
            base, move_data, combo, i, is_active, juggle_count, hit_idx,
            is_light_starter, dr_penalty_active, starter_offset, is_sa_cancel, is_dr_variant
        )
        total += dmg

    return total, hit_idx, juggle_count, is_active, is_light_starter, has_mid_combo_dr, starter_offset


@dataclass(frozen=True)
class State:
    combo: Tuple[str, ...]
    advantage: Optional[int]
    position: str
    drive_used: float
    super_used: int
    portal: Tuple  # (active, is_od, frames_remaining, setup_complete)
    # 以下通过 evaluate_combo 缓存
    damage: int = 0
    hit_index: int = 0
    juggle_count: int = 0
    is_light_starter: bool = False
    has_mid_combo_dr: bool = False
    starter_offset: int = 0
    portal_elapsed: int = 0

    @staticmethod
    def from_combo(combo: Tuple[str, ...], advantage: Optional[int], position: str,
                   drive_used: float, super_used: int, portal: PortalState, moves: Dict, from_to: Dict,
                   portal_elapsed: int = 0):
        damage, hit_index, juggle_count, _, is_light_starter, has_mid_combo_dr, starter_offset = evaluate_combo(list(combo), moves, from_to)
        portal_tuple = (portal.active, portal.is_od, portal.frames_remaining, portal.setup_complete)
        return State(
            combo=combo, advantage=advantage, position=position,
            drive_used=drive_used, super_used=super_used,
            portal=portal_tuple,
            damage=damage, hit_index=hit_index, juggle_count=juggle_count,
            is_light_starter=is_light_starter, has_mid_combo_dr=has_mid_combo_dr,
            starter_offset=starter_offset,
            portal_elapsed=portal_elapsed
        )

    def get_portal(self) -> PortalState:
        p = PortalState()
        p.active, p.is_od, p.frames_remaining, p.setup_complete = self.portal
        return p


def _state_key(s: State) -> Tuple:
    return (s.combo, s.position, s.drive_used, s.super_used, s.juggle_count, s.portal, s.portal_elapsed)


def _init_global_max_raw_damage(moves: Dict):
    global _GLOBAL_MAX_RAW_DAMAGE
    _GLOBAL_MAX_RAW_DAMAGE = 0
    for name, m in moves.items():
        dmg = parse_damage(m.get('damage', '-'), name, in_air_juggle=False)
        if dmg > _GLOBAL_MAX_RAW_DAMAGE:
            _GLOBAL_MAX_RAW_DAMAGE = dmg


def _heuristic(s: State) -> int:
    """乐观的剩余伤害上界"""
    remaining_super = max(0, 3 - s.super_used)
    remaining_drive = max(0, 6 - s.drive_used)
    # 资源估算剩余步数（非常乐观的估计）
    estimated_steps = min(20, max(0, int(remaining_super * 3 + remaining_drive * 1.5)))
    total = 0
    for i in range(estimated_steps):
        sc = get_scaling(s.hit_index + i, s.is_light_starter, s.has_mid_combo_dr, s.starter_offset)
        total += int(_GLOBAL_MAX_RAW_DAMAGE * sc)
    return total


# ========== Successor 生成 ==========
def get_successors(state: State, moves: Dict, from_to: Dict, constraints, dr_followups: List[str]) -> List[State]:
    successors = []
    if not state.combo:
        return successors

    last = state.combo[-1]
    portal = state.get_portal()

    excluded = getattr(constraints, 'excluded_moves', set())
    portal_duration = 70 if portal.is_od else 100

    # SA moves have no successors
    if last in SUPER_ART_COSTS or last in {'214K', '214KK'}:
        return successors

    # ---- 主动选择下一招 ----
    next_moves = []

    if last == 'MPMK or 66':
        if len(state.combo) < 2:
            return successors
        source_move = state.combo[-2]
        if not source_move:
            return successors
        source_base = clean_move_name(source_move)
        source_data = moves.get(source_base, {})
        source_hitstun = source_data.get('hitstun')
        cancel_window = CANCEL_WINDOW.get(source_base, (1, 0))
        active_frame, extra_frames = cancel_window
        source_active = source_data.get('active', 0)
        if extra_frames > 0:
            cancel_timing = source_active + extra_frames
        else:
            cancel_timing = active_frame
        for m in dr_followups:
            if state.super_used + get_super_cost(m) > constraints.max_super:
                continue
            if state.drive_used + get_drive_cost(m) > constraints.max_drive and get_drive_cost(m) > 0:
                continue
            m_clean = clean_move_name(m)
            m_data = moves.get(m_clean, {})
            m_startup = m_data.get('startup')
            if source_hitstun is not None and m_startup is not None:
                total_frames = cancel_timing + DRIVE_RUSH_LAG + m_startup
                if total_frames > source_hitstun:
                    continue
            next_moves.append((m, state.position, None))
    elif last in from_to:
        # 214K, 214KK and all SA cannot connect to any move
        if last in {'214K', '214KK'} or last in SUPER_ART_COSTS:
            pass
        else:
            for info in from_to[last]:
                to_move = info[0]
                if to_move in PORTAL_SETTER_MOVES:
                    continue
                if to_move in {'214P~214HP', '214PP~214HP'}:
                    continue
                if to_move in PORTAL_TELEPORT_MOVES:
                    continue
                if portal.active and to_move in {'214K', '214KK'}:
                    continue
                can_conn, new_pos = can_connect(last, info, state.position)
                if can_conn:
                    hit_adv = parse_frame_value(info[2])
                    next_moves.append((to_move, new_pos, hit_adv))

    elif last in SPIKE_HIT_ADV:
        spike_adv = SPIKE_HIT_ADV[last]
        for move_name, move_data in moves.items():
            if move_name in EXCLUDED_AFTER_SPIKE:
                continue
            if move_name in PORTAL_SETTER_MOVES:
                continue
            if move_name in PORTAL_TELEPORT_MOVES:
                continue
            if move_name in PORTAL_MANUAL_SPIKE_MOVES.values() or move_name in PORTAL_AUTO_SPIKE_MOVES.values():
                continue
            if move_name in {'214P~214HP', '214PP~214HP', '214P~214LP/MP'} and not portal.active:
                continue
            if move_name.startswith('j.'):
                continue
            if '(ca)' in move_name:
                continue
            juggle_list = move_data.get('jl', [0])
            if juggle_list and max(juggle_list) == 0:
                continue
            startup = move_data.get('startup')
            if startup is not None and spike_adv >= startup:
                next_moves.append((move_name, state.position, spike_adv))

    # 裂隙设置
    if not portal.active:
        last_clean = last.replace('(After drive rush) ', '').split('-')[-1]
        last_data = moves.get(last_clean, {})
        hit_adv = last_data.get('hit_adv')
        if hit_adv is not None and hit_adv >= 54:
            if state.drive_used + 0 <= constraints.max_drive:
                next_moves.append(('214P', state.position, hit_adv))
        if hit_adv is not None and hit_adv >= 44:
            if state.drive_used + 2 <= constraints.max_drive:
                next_moves.append(('214PP', state.position, hit_adv))

    # 传送 / 手动刺
    if portal.can_use():
        spike_move = PORTAL_MANUAL_SPIKE_MOVES[portal.is_od]
        next_moves.append((spike_move, state.position, SPIKE_HIT_ADV[spike_move]))
        if any(info[0] == '214P~214LP/MP' for info in from_to.get(last, [])):
            for info in from_to[last]:
                if info[0] == '214P~214LP/MP':
                    can_conn, new_pos = can_connect(last, info, state.position)
                    if can_conn:
                        hit_adv = parse_frame_value(info[2])
                        next_moves.append(('214P~214LP/MP', new_pos, hit_adv))

    # 排除不想使用的招式
    next_moves = [(m, p, a) for m, p, a in next_moves if m not in excluded]

    for next_move, new_pos, new_adv in next_moves:
        if not can_use_chain_cancel(list(state.combo), next_move):
            continue
        if not validate_236P_to_22P(list(state.combo), next_move):
            continue
        if last in LIMITED_236P and next_move in STRIBOG_MOVES and len(state.combo) >= 2:
            continue

        new_drive = state.drive_used + get_drive_cost(next_move)
        new_super = state.super_used + get_super_cost(next_move)
        if new_super > constraints.max_super:
            continue
        if new_drive > constraints.max_drive and get_drive_cost(next_move) > 0:
            continue

        can_hit, new_juggle = process_move_juggle(next_move, state.juggle_count, moves)
        if not can_hit:
            continue

        # 计算接上 next_move 后的累计帧数（修正 last 的 cancel/frame 差异）
        base = state.portal_elapsed
        is_cancel = False
        for info in from_to.get(last, []):
            if info[0] == next_move and 'Cancel' in info[3]:
                is_cancel = True
                break

        if is_cancel:
            last_full = get_move_full_frames(last, moves, state.juggle_count)
            last_cancel = get_move_cancel_frames(last, moves)
            base = base - last_full + last_cancel

        next_full = get_move_full_frames(next_move, moves, new_juggle)
        current_elapsed = base
        new_elapsed = base + next_full

        next_startup = moves.get(clean_move_name(next_move), {}).get('startup', 0) or 0
        if portal.active and current_elapsed + next_startup >= portal_duration:
            continue

        if portal.active and new_elapsed >= portal_duration:
            # spike 在 next_move 之后触发
            spike_move = PORTAL_AUTO_SPIKE_MOVES[portal.is_od]
            spike_drive = new_drive + get_drive_cost(spike_move)
            spike_super = new_super + get_super_cost(spike_move)
            if spike_super <= constraints.max_super and (spike_drive <= constraints.max_drive or get_drive_cost(spike_move) == 0):
                if spike_move not in excluded:
                    can_hit_spike, _ = process_move_juggle(spike_move, new_juggle, moves)
                    if can_hit_spike:
                        spike_state = State.from_combo(
                            state.combo + (next_move, spike_move), SPIKE_HIT_ADV[spike_move],
                            state.position, spike_drive, spike_super,
                            PortalState(), moves, from_to, portal_elapsed=0
                        )
                        successors.append(spike_state)
            continue

        new_portal = copy.deepcopy(portal)
        if next_move == '214P':
            new_portal = PortalState()
            new_portal.set_portal(is_od=False)
            new_elapsed = get_move_full_frames(next_move, moves, new_juggle)
        elif next_move == '214PP':
            new_portal = PortalState()
            new_portal.set_portal(is_od=True)
            new_elapsed = get_move_full_frames(next_move, moves, new_juggle)
        elif next_move in {'214P~214HP', '214PP~214HP', '214P~214LP/MP'}:
            new_portal = PortalState()
            new_elapsed = 0

        ns = State.from_combo(
            state.combo + (next_move,), new_adv, new_pos, new_drive, new_super,
            new_portal, moves, from_to,
            portal_elapsed=new_elapsed if new_portal.active else 0
        )
        successors.append(ns)

    return successors


# ========== 构建初始状态 ==========
def build_initial_states(mode: str, starter_move: Optional[str], advantage: Optional[int],
                         constraints, moves: Dict, from_to: Dict, from_to_counter: Dict,
                         hit_condition: str = 'normal',
                         portal_type: Optional[str] = None,
                         portal_elapsed: int = 0) -> List[State]:
    dr_followups = [m for m in from_to.keys() if m.startswith('(After drive rush) ')]
    states = []

    # 初始化裂隙
    portal = PortalState()
    if portal_type:
        is_od = portal_type == 'od'
        portal.set_portal(is_od=is_od)
        base_frames = 70 if is_od else 100
        portal.frames_remaining = max(0, base_frames - portal_elapsed)
        portal.tick(0)

    portal_duration = 70 if (portal.is_od if portal_type else False) else 100

    if mode == '1':
        # 已知起手招式 + 有利帧
        if not starter_move:
            return states
        # 根据命中情况拼接后缀并选择连接表
        if hit_condition == 'counter':
            starter_move = starter_move + ' (Counter)'
            first_conn_table = from_to_counter
        elif hit_condition == 'punish_counter':
            starter_move = starter_move + ' (Punish Counter)'
            first_conn_table = from_to_counter
        else:
            first_conn_table = from_to
        if starter_move not in moves:
            print(f"错误：招式 '{starter_move}' 不在数据表中，请检查输入。")
            return states
        _, jc = process_move_juggle(starter_move, 0, moves)
        # 检查起手资源
        d = get_drive_cost(starter_move)
        s = get_super_cost(starter_move)
        if s > constraints.max_super or d > constraints.max_drive:
            return states
        # Normal 起手可只用单招状态（后续从普通连接表扩展）
        # Counter/PC 起手需在 counter 连接表中预扩展第二招，因为普通连接表不含该 key
        if hit_condition != 'normal':
            found_followup = False
            for info in first_conn_table.get(starter_move, []):
                can_conn, pos = can_connect(starter_move, info, constraints.position)
                if not can_conn:
                    continue
                second = info[0]
                if second in {'214P~214HP', '214PP~214HP', '214P~214LP/MP'}:
                    continue
                total_drive = d + get_drive_cost(second)
                total_super = s + get_super_cost(second)
                if total_super > constraints.max_super:
                    continue
                if total_drive > constraints.max_drive and get_drive_cost(second) > 0:
                    continue
                can_juggle, init_juggle = process_move_juggle(second, jc, moves)
                if can_juggle:
                    hit_adv = parse_frame_value(info[2])
                    elapsed = get_move_full_frames(starter_move, moves, 0) + get_move_full_frames(second, moves, init_juggle)

                    if portal.active and elapsed >= portal_duration:
                        auto_spike = PORTAL_AUTO_SPIKE_MOVES.get(portal.is_od, '214P(a)')
                        spike_state = State.from_combo(
                            (starter_move, second, auto_spike), SPIKE_HIT_ADV[auto_spike], pos,
                            total_drive + get_drive_cost(auto_spike), total_super + get_super_cost(auto_spike),
                            PortalState(), moves, from_to, portal_elapsed=0
                        )
                        states.append(spike_state)
                        found_followup = True
                        continue

                    state = State.from_combo((starter_move, second), hit_adv, pos, total_drive, total_super, copy.deepcopy(portal), moves, from_to, portal_elapsed=elapsed)
                    states.append(state)
                    found_followup = True
            if not found_followup:
                # 没有有效后续时，回退到单招状态
                elapsed = get_move_full_frames(starter_move, moves, 0)
                if portal.active and elapsed >= portal_duration:
                    auto_spike = PORTAL_AUTO_SPIKE_MOVES.get(portal.is_od, '214P(a)')
                    spike_state = State.from_combo(
                        (starter_move, auto_spike), SPIKE_HIT_ADV[auto_spike], constraints.position,
                        d + get_drive_cost(auto_spike), s + get_super_cost(auto_spike),
                        PortalState(), moves, from_to, portal_elapsed=0
                    )
                    states.append(spike_state)
                else:
                    state = State.from_combo((starter_move,), advantage, constraints.position, d, s, portal, moves, from_to, portal_elapsed=elapsed)
                    states.append(state)
        else:
            elapsed = get_move_full_frames(starter_move, moves, 0)
            if portal.active and elapsed >= portal_duration:
                auto_spike = PORTAL_AUTO_SPIKE_MOVES.get(portal.is_od, '214P(a)')
                spike_state = State.from_combo(
                    (starter_move, auto_spike), SPIKE_HIT_ADV[auto_spike], constraints.position,
                    d + get_drive_cost(auto_spike), s + get_super_cost(auto_spike),
                    PortalState(), moves, from_to, portal_elapsed=0
                )
                states.append(spike_state)
            else:
                state = State.from_combo((starter_move,), advantage, constraints.position, d, s, portal, moves, from_to, portal_elapsed=elapsed)
                states.append(state)

    elif mode == '2':
        # 仅有利帧 -> 所有 startup <= advantage 的招式作为起手
        if advantage is None:
            return states
        for name, mdata in moves.items():
            if name.startswith('(After drive rush)'):
                continue
            if name in {'MPMK or 66'}:
                continue
            startup = mdata.get('startup')
            if startup is None or startup > advantage:
                continue
            d = get_drive_cost(name)
            s = get_super_cost(name)
            if s > constraints.max_super or d > constraints.max_drive:
                continue
            can_hit, jc = process_move_juggle(name, 0, moves)
            if not can_hit:
                continue
            # 假设打中后有利帧为 hit_adv（若连接表中有后续则可进一步推导）
            hit_adv = mdata.get('hit_adv')
            elapsed = get_move_full_frames(name, moves, 0)
            if portal.active and elapsed >= portal_duration:
                auto_spike = PORTAL_AUTO_SPIKE_MOVES.get(portal.is_od, '214P(a)')
                spike_state = State.from_combo(
                    (name, auto_spike), SPIKE_HIT_ADV[auto_spike], constraints.position,
                    d + get_drive_cost(auto_spike), s + get_super_cost(auto_spike),
                    PortalState(), moves, from_to, portal_elapsed=0
                )
                states.append(spike_state)
            else:
                state = State.from_combo((name,), hit_adv, constraints.position, d, s, copy.deepcopy(portal), moves, from_to, portal_elapsed=elapsed)
                states.append(state)

    else:
        # 模式3：任意地面起手（不考虑有利帧，直接用 from_to 的 starter 逻辑）
        base_starters = [m for m in from_to.keys()
                         if m not in {'MPMK or 66'} and not m.startswith('(After drive rush) ')]
        starting_moves = base_starters + ['MPMK~66']
        for starter in starting_moves:
            if starter == 'MPMK~66':
                for followup in dr_followups:
                    total_drive = 1 + get_drive_cost(followup)
                    total_super = get_super_cost(followup)
                    if total_super <= constraints.max_super and total_drive <= constraints.max_drive:
                        _, init_juggle = process_move_juggle(followup, 0, moves)
                        elapsed = get_move_full_frames(starter, moves, 0) + get_move_full_frames(followup, moves, init_juggle)
                        if portal.active and elapsed >= portal_duration:
                            auto_spike = PORTAL_AUTO_SPIKE_MOVES.get(portal.is_od, '214P(a)')
                            spike_state = State.from_combo(
                                (starter, followup, auto_spike), SPIKE_HIT_ADV[auto_spike], '-',
                                total_drive + get_drive_cost(auto_spike), total_super + get_super_cost(auto_spike),
                                PortalState(), moves, from_to, portal_elapsed=0
                            )
                            states.append(spike_state)
                        else:
                            state = State.from_combo((starter, followup), None, '-', total_drive, total_super, copy.deepcopy(portal), moves, from_to, portal_elapsed=elapsed)
                            states.append(state)
            else:
                starter_elapsed = get_move_full_frames(starter, moves, 0)
                if portal.active and starter_elapsed >= portal_duration:
                    auto_spike = PORTAL_AUTO_SPIKE_MOVES.get(portal.is_od, '214P(a)')
                    spike_state = State.from_combo(
                        (starter, auto_spike), SPIKE_HIT_ADV[auto_spike], '-',
                        get_drive_cost(starter) + get_drive_cost(auto_spike), get_super_cost(starter) + get_super_cost(auto_spike),
                        PortalState(), moves, from_to, portal_elapsed=0
                    )
                    states.append(spike_state)
                    continue

                for info in from_to.get(starter, []):
                    can_conn, pos = can_connect(starter, info, '-')
                    if not can_conn:
                        continue
                    second = info[0]
                    # Skip manual spike moves (disallowed to connect from starter in initial state)
                    if second in {'214P~214HP', '214PP~214HP', '214P~214LP/MP'}:
                        continue
                    # Skip portal setter moves when portal is already active
                    if portal.active and second in PORTAL_SETTER_MOVES:
                        continue
                    total_drive = get_drive_cost(starter) + get_drive_cost(second)
                    total_super = get_super_cost(starter) + get_super_cost(second)
                    if total_super <= constraints.max_super and (total_drive <= constraints.max_drive or get_drive_cost(second) == 0):
                        _, starter_juggle = process_move_juggle(starter, 0, moves)
                        can_juggle, init_juggle = process_move_juggle(second, starter_juggle, moves)
                        if can_juggle:
                            hit_adv = parse_frame_value(info[2])
                            elapsed = starter_elapsed + get_move_full_frames(second, moves, init_juggle)

                            if portal.active and elapsed >= portal_duration:
                                auto_spike = PORTAL_AUTO_SPIKE_MOVES.get(portal.is_od, '214P(a)')
                                spike_state = State.from_combo(
                                    (starter, second, auto_spike), SPIKE_HIT_ADV[auto_spike], pos,
                                    total_drive + get_drive_cost(auto_spike), total_super + get_super_cost(auto_spike),
                                    PortalState(), moves, from_to, portal_elapsed=0
                                )
                                states.append(spike_state)
                                continue

                            state = State.from_combo((starter, second), hit_adv, pos, total_drive, total_super, copy.deepcopy(portal), moves, from_to, portal_elapsed=elapsed)
                            states.append(state)
    return states


# ========== A* 搜索 ==========
def astar_search(initial_states: List[State], moves: Dict, from_to: Dict, constraints, dr_followups: List[str]) -> Optional[State]:
    open_heap = []
    counter = 0
    visited: Dict[Tuple, int] = {}
    best_goal: Optional[State] = None
    best_goal_damage = -1

    for s in initial_states:
        f = s.damage + _heuristic(s)
        heapq.heappush(open_heap, (-f, counter, s))
        counter += 1
        key = _state_key(s)
        visited[key] = s.damage

    while open_heap:
        neg_f, _, state = heapq.heappop(open_heap)
        f = -neg_f

        # 剪枝：乐观上界已无法超越当前最佳
        if f <= best_goal_damage:
            break

        # 判断是否为终止状态
        is_goal = False
        if constraints.must_end_with:
            if state.combo and state.combo[-1] == constraints.must_end_with:
                is_goal = True
        else:
            succs = get_successors(state, moves, from_to, constraints, dr_followups)
            # 过滤设置裂隙后直接结束的连段（<3 招维持）
            if not succs:
                if len(state.combo) >= 3 and state.combo[-1] in PORTAL_SETTER_MOVES:
                    is_goal = False
                else:
                    is_goal = True

        # 额外：最低收招有利帧约束
        if is_goal and constraints.min_final_advantage is not None:
            if state.advantage is None or state.advantage < constraints.min_final_advantage:
                is_goal = False

        if is_goal:
            if state.damage > best_goal_damage:
                best_goal_damage = state.damage
                best_goal = state
            continue

        # 扩展
        succs = get_successors(state, moves, from_to, constraints, dr_followups)
        for ns in succs:
            nf = ns.damage + _heuristic(ns)
            if nf <= best_goal_damage:
                continue
            key = _state_key(ns)
            if key in visited and visited[key] >= ns.damage:
                continue
            visited[key] = ns.damage
            heapq.heappush(open_heap, (-nf, counter, ns))
            counter += 1

    return best_goal


# ========== Beam Search ==========
def _state_category(s: State) -> Tuple:
    """多样性分类：绿冲次数、裂隙状态、超杀使用量、连段长度"""
    dr_count = sum(1 for m in s.combo if m == 'MPMK or 66')
    dr_bucket = min(dr_count, 2)
    portal_bucket = 0
    if s.portal[0]:
        portal_bucket = 1 if s.portal[3] else 1  # active
    if any(m in PORTAL_MANUAL_SPIKE_MOVES.values() or m in PORTAL_TELEPORT_MOVES for m in s.combo):
        portal_bucket = 2
    super_bucket = s.super_used
    length_bucket = len(s.combo) // 2
    return (dr_bucket, portal_bucket, super_bucket, length_bucket)


def _select_with_diversity(states: List[State], width: int) -> List[State]:
    """先按类别保留最佳代表，再补全局最优"""
    states.sort(key=lambda s: s.damage + _heuristic(s), reverse=True)
    categories: Dict[Tuple, State] = {}
    for s in states:
        cat = _state_category(s)
        if cat not in categories or (s.damage + _heuristic(s)) > (categories[cat].damage + _heuristic(categories[cat])):
            categories[cat] = s

    diverse = list(categories.values())
    diverse.sort(key=lambda s: s.damage + _heuristic(s), reverse=True)

    selected_ids = {id(s) for s in diverse}
    result = list(diverse)

    for s in states:
        if id(s) in selected_ids:
            continue
        result.append(s)
        if len(result) >= width:
            break
    return result[:width]


def beam_search(initial_states: List[State], moves: Dict, from_to: Dict, constraints, dr_followups: List[str],
                beam_width: int = 250, max_depth: int = 30) -> List[State]:
    current_beam = list(initial_states)
    completed = []
    seen_beam: Set[Tuple] = set()

    for state in current_beam:
        seen_beam.add(_state_key(state))

    for step in range(max_depth):
        next_beam = []
        for state in current_beam:
            succs = get_successors(state, moves, from_to, constraints, dr_followups)
            if not succs:
                # 判断是否为有效终点
                valid = True
                if len(state.combo) >= 3 and state.combo[-1] in PORTAL_SETTER_MOVES:
                    valid = False
                if constraints.must_end_with and (not state.combo or state.combo[-1] != constraints.must_end_with):
                    valid = False
                if constraints.min_final_advantage is not None and (state.advantage is None or state.advantage < constraints.min_final_advantage):
                    valid = False
                if valid:
                    completed.append(state)
            else:
                for ns in succs:
                    k = _state_key(ns)
                    if k in seen_beam:
                        continue
                    seen_beam.add(k)
                    next_beam.append(ns)
        if not next_beam:
            break
        current_beam = _select_with_diversity(next_beam, beam_width)
        for s in current_beam:
            is_goal = False
            if constraints.must_end_with and s.combo and s.combo[-1] == constraints.must_end_with:
                is_goal = True
            if is_goal:
                if constraints.min_final_advantage is None or (s.advantage is not None and s.advantage >= constraints.min_final_advantage):
                    completed.append(s)

    # 未完成的 beam 成员也作为备选
    completed.extend(current_beam)
    completed.sort(key=lambda s: s.damage, reverse=True)
    seen = set()
    unique = []
    for s in completed:
        if s.combo not in seen:
            seen.add(s.combo)
            unique.append(s)
    return unique[:35]


# ========== 格式化输出 ==========
def format_combo(combo: Tuple[str, ...], position: str, moves: Dict, from_to: Dict) -> str:
    result = []
    for move in combo:
        move_clean = move.replace('(After drive rush) ', '')
        if '-' in move_clean and '~' not in move_clean:
            parts = move_clean.split('-')
            if len(parts) == 2:
                base, deriv = parts
                if move.startswith('(After drive rush) '):
                    result.append(f'(After drive rush) {base}')
                    result.append(deriv)
                else:
                    result.append(base)
                    result.append(deriv)
            else:
                result.append(move)
        else:
            result.append(move)
    pos_str = ''
    if position == 'board edge':
        pos_str = ' [board edge]'
    elif position == 'in the board':
        pos_str = ' [in the board]'
    damage = calculate_damage_from_state(combo, moves, from_to)
    drive = sum(get_drive_cost(m) for m in combo)
    super_ = sum(get_super_cost(m) for m in combo)
    return f"{' > '.join(result)} (~{damage} damage, {super_} super, {drive:.1f} drive){pos_str}"


def calculate_damage_from_state(combo: Tuple[str, ...], moves: Dict, from_to: Dict) -> int:
    damage, _, _, _, _, _, _ = evaluate_combo(list(combo), moves, from_to)
    return damage


# ========== 交互入口 ==========
def main():
    print("=" * 50)
    print("JP Combo Finder (A* + Beam Search)")
    print("=" * 50)

    print("\n加载数据中...")
    try:
        moves = load_moves(DATA_DIR / 'JP-data.csv')
        punish_map = _load_punish_adv_map(DATA_DIR / 'JP-data.csv')
        augment_counter_moves(moves, punish_map)
        from_to = load_connections(DATA_DIR / 'JP-generated_connecting_moves.csv')
        from_to_counter = load_connections(DATA_DIR / 'JP-generated_connecting_from_counter_moves.csv')

        # 注入虚拟裂隙刺招式（兼容 evaluate_combo / process_move_juggle）
        for virtual, base in SPIKE_DAMAGE_BASE.items():
            if base in moves:
                moves[virtual] = copy.deepcopy(moves[base])
    except FileNotFoundError as e:
        print(f"错误：找不到数据文件 ({e})")
        print(f"请确保数据文件在 {DATA_DIR} 目录下。")
        return

    _init_global_max_raw_damage(moves)
    dr_followups = [m for m in from_to.keys() if m.startswith('(After drive rush) ')]

    print(f"招式数: {len(moves)}，连接数: {len(from_to)}，绿冲后续: {len(dr_followups)}")

    print("\n--- 输入搜索条件 ---")
    print("请选择起始模式：")
    print("  1) 已命中某一招，以该招为起点")
    print("  2) 仅当前有利帧（不指定起手招式）")
    print("  3) 任意地面起手")
    mode = input("请选择 [1/2/3]: ").strip()

    starter_move = None
    advantage = None
    hit_condition = 'normal'

    if mode == '1':
        starter_move = input("当前已打中的招式（如 5HP）: ").strip()
        print("\n命中情况：")
        print("  1) 普通")
        print("  2) Counter")
        print("  3) Punish Counter")
        hit_input = input("请选择 [1/2/3] [默认 1]: ").strip() or '1'
        if hit_input == '2':
            hit_condition = 'counter'
        elif hit_input == '3':
            hit_condition = 'punish_counter'
        else:
            hit_condition = 'normal'
        advantage = int(input("该招式剩余有利帧: ").strip())
    elif mode == '2':
        advantage = int(input("当前有利帧: ").strip())
    else:
        mode = '3'

    print("\n当前位置：")
    print("  1) 板边 (board edge)")
    print("  2) 板中 (in the board)")
    print("  3) 任意 (-)")
    pos_input = input("请选择 [1/2/3] [默认 3]: ").strip() or '3'
    if pos_input == '1':
        position = 'board edge'
    elif pos_input == '2':
        position = 'in the board'
    else:
        position = '-'

    max_super = int(input("\n最多可用 Super 数量 (0-3) [默认 3]: ").strip() or "3")
    max_drive = float(input("最多可用 Drive 数量 (0-6) [默认 6]: ").strip() or "6")

    must_end_with = input("\n必须以哪一招收尾? (直接回车=无约束): ").strip() or None
    min_final_adv_str = input("连段结束后最低有利帧要求? (直接回车=无约束): ").strip()
    min_final_advantage = int(min_final_adv_str) if min_final_adv_str else None

    print("\n搜索开始时场上是否已有裂隙？")
    print("  1) 普通裂隙 (214P)")
    print("  2) OD裂隙 (214PP)")
    print("  3) 无")
    portal_input = input("请选择 [1/2/3] [默认 3]: ").strip() or '3'
    portal_type = None
    portal_elapsed = 0
    if portal_input == '1':
        portal_type = 'normal'
        portal_elapsed = int(input("裂隙已存在多少帧? [默认 0]: ").strip() or "0")
        if portal_elapsed > 100:
            print("警告：普通裂隙最多存在 100 帧，已重置为 100。")
            portal_elapsed = 100
    elif portal_input == '2':
        portal_type = 'od'
        portal_elapsed = int(input("裂隙已存在多少帧? [默认 0]: ").strip() or "0")
        if portal_elapsed > 70:
            print("警告：OD裂隙最多存在 70 帧，已重置为 70。")
            portal_elapsed = 70

    excluded_str = input("\n是否有不想使用的招式？（多个用逗号分隔，如 214P, 236KK，直接回车=无）: ").strip()
    excluded_moves = set(m.strip() for m in excluded_str.split(',') if m.strip()) if excluded_str else set()

    constraints = SimpleNamespace(
        max_super=max_super,
        max_drive=max_drive,
        position=position,
        must_end_with=must_end_with,
        min_final_advantage=min_final_advantage,
        excluded_moves=excluded_moves,
    )

    print("\n构建初始状态...")
    initial_states = build_initial_states(
        mode, starter_move, advantage, constraints, moves,
        from_to, from_to_counter,
        hit_condition, portal_type, portal_elapsed
    )
    print(f"初始状态数: {len(initial_states)}")
    if not initial_states:
        print("没有可用的初始状态，请放宽条件。")
        return

    # 收集结果写入文件
    result_lines = []
    result_lines.append(f"\n{'='*50}")
    result_lines.append(f"搜索时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    display_starter = starter_move or '-'
    if mode == '1' and hit_condition != 'normal':
        display_starter = f"{starter_move} ({hit_condition.replace('_', ' ').title()})"
    hit_display = {'normal': '普通', 'counter': 'Counter', 'punish_counter': 'Punish Counter'}.get(hit_condition, hit_condition)
    result_lines.append(f"模式: {mode}, 起手: {display_starter}, 有利帧: {advantage or '-'}, 命中: {hit_display}, 位置: {position}")
    result_lines.append(f"Max Super: {max_super}, Max Drive: {max_drive}")
    result_lines.append(f"必须以哪一招收尾: {must_end_with if must_end_with else '无'}")
    result_lines.append(f"最低结束有利帧: {min_final_advantage if min_final_advantage is not None else '无'}")
    if portal_type:
        base_frames = 100 if portal_type == 'normal' else 70
        remaining = base_frames - portal_elapsed
        portal_display = f"{portal_type} (剩余 {remaining} 帧)"
    else:
        portal_display = "无"
    result_lines.append(f"初始裂隙: {portal_display}")
    result_lines.append(f"排除招式: {', '.join(sorted(excluded_moves)) if excluded_moves else '无'}")
    result_lines.append(f"初始状态数: {len(initial_states)}")
    result_lines.append('='*50)

    print("\n[A*] 搜索最优连段中...")
    best = astar_search(initial_states, moves, from_to, constraints, dr_followups)
    if best:
        best_combo_str = format_combo(best.combo, best.position, moves, from_to)
        print("\n>> 最优连段（A*）:")
        print(best_combo_str)
        result_lines.append("\n>> 最优连段（A*）:")
        result_lines.append(best_combo_str)
    else:
        msg = "未找到满足条件的连段。"
        print(msg)
        result_lines.append(msg)

    print("\n[Beam Search] 搜索前 30 条优质连段中...")
    candidates = beam_search(initial_states, moves, from_to, constraints, dr_followups)
    print(f"找到 {len(candidates)} 条候选连段（输出前 30）\n")
    result_lines.append(f"\n[Beam Search] 找到 {len(candidates)} 条候选连段（输出前 30）:")
    for idx, s in enumerate(candidates[:30], start=1):
        combo_str = f"{idx:2d}. {format_combo(s.combo, s.position, moves, from_to)}"
        print(combo_str)
        result_lines.append(combo_str)

    # 写入文件
    with open('JP_combo_find.txt', 'w', encoding='utf-8') as f:
        f.write('\n'.join(result_lines) + '\n')
    print("\n结果已保存到 JP_combo_find.txt")


if __name__ == '__main__':
    main()

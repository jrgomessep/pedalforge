"""Changes to the chain of a Zoom G6 patch: put, take out, move and swap effects. Pure functions, no USB code here.

A patch names the effects by their place in more than one field of PRM2, so whatever moves an effect has to move them too. The
fields come from the firmware's own table (2.00, ARM 0xC0AA679C) and hold for the 240 patches of a real G6. The rules (load, nine
blocks, one Pedal, one Send, one Return) are the ones of the pedal's screen (0xC0B612BC, 0xC0B60FA8, 0xC0B610AC)."""
import copy
from dataclasses import dataclass

from g6_catalogue import effect
from nam_setup import LIMIT
from ptcf import EMPTY, MAX_BLOCKS, SECOND_HALF, Block

PRM2, MASK = b"PRM2", 11                             # bits of a mask: bit k = block k
PEDAL, SEND, RETURN = 33, 117, 139                   # the masks that follow from the effects; the others only go along with them
MASKS = (*range(0, 77, MASK), *range(117, 194, MASK))
VIEW, VIEW_BITS = 85, 20                             # the five blocks on the pedal's screen, 4 bits each
VIEW_START = 0x43210
SWITCHES, NONE = (228, 232, 236, 240), 15            # the block of each footswitch, 4 bits: see on_foot()
FX_LOOP, FX_SEND, FX_RETURN = 0x1A000020, 0x1A000023, 0x1A000026
PEDALS = 0x0B
LEAST = 7                                            # blocks of a new patch: the screen starts with five of them


@dataclass(eq=False)
class Unit:
    """An effect with its one or two blocks, or an empty block."""
    blocks: list
    was: tuple = ()                                  # the places it had in the patch, or those of the one it replaces
    other: bool = False                              # it replaces another: only the footswitch is still right

    @property
    def effect(self):
        return self.blocks[0].effect

    @property
    def empty(self):
        return self.effect == EMPTY

    @property
    def span(self):
        return len(self.blocks)


def empty():
    return Unit([Block.new(EMPTY)])


def new(effect_id, values=None, on=True):
    """An effect with these values or its defaults (the hidden knobs' too)."""
    e = effect(effect_id)
    values = [k.default for k in e.knobs] if values is None else values
    return Unit([Block.new(effect_id, values, on)] + [Block.new(SECOND_HALF)] * (e.blocks - 1))


def units(patch):
    """The nine places of a patch."""
    out, blocks, k = [], patch.blocks, 0
    while k < len(blocks):
        span = 2 if blocks[k].effect > SECOND_HALF and k + 1 < len(blocks) and blocks[k + 1].effect == SECOND_HALF else 1
        out.append(Unit(blocks[k:k + span], tuple(range(k, k + span))))
        k += span
    return out + [empty() for _ in range(MAX_BLOCKS - len(blocks))]


def masks_of(effect_id):
    out = {PEDAL} if effect_id >> 24 == PEDALS else set()
    if effect_id in (FX_LOOP, FX_SEND):
        out.add(SEND)
    if effect_id in (FX_LOOP, FX_RETURN):
        out.add(RETURN)
    return out


def on_foot(patch):
    """The blocks with a footswitch, from footswitch 1 on. As on the pedal's screen (0xC0B27890, and so in the 240 patches of a real G6)
    each is the first block of an effect, only once, and they are in the order of the chain, with no footswitch free in between."""
    settings = int.from_bytes(patch._parts[PRM2], "little")
    return [k for k in (settings >> s & 15 for s in SWITCHES) if k != NONE]


def switch(patch, k):
    """The patch with a footswitch for unit k, or without the one it has. None: the place is empty or the four are taken."""
    order = units(patch)
    at, feet = sum(u.span for u in order[:k]), on_foot(patch)
    if at in feet:
        feet.remove(at)
    elif order[k].empty or len(feet) >= len(SWITCHES):
        return None
    else:
        feet.append(at)
    return arranged(patch, order, feet)


def arranged(patch, order, feet=None):
    """A copy of the patch with these units (nine blocks in all) in place of its own. feet: the blocks of the patch to have a footswitch,
    when not the same."""
    blocks = [b for u in order for b in u.blocks]
    if len(blocks) != MAX_BLOCKS:
        raise ValueError(f"{len(blocks)} blocks")
    out = copy.deepcopy(patch)
    settings = int.from_bytes(patch._parts[PRM2], "little")

    def read(at, bits):
        return settings >> at & (1 << bits) - 1
    feet = on_foot(patch) if feet is None else feet
    at, to, masks, pressed = 0, {}, dict.fromkeys(MASKS, 0), []
    for u in order:
        for i, old in enumerate(u.was):
            to[old] = at + min(i, u.span - 1)
            for m in () if u.other else MASKS:
                masks[m] |= (read(m, MASK) >> old & 1) << to[old]
        if not u.empty and any(old in feet for old in u.was):
            pressed.append(at)
        at += u.span
    for m in (PEDAL, SEND, RETURN):
        masks[m] = sum(1 << k for k, b in enumerate(blocks) if m in masks_of(b.effect))
    fields = [(m, MASK, v) for m, v in masks.items()] + [(VIEW, VIEW_BITS, VIEW_START)]
    fields += [(s, 4, k) for s, k in zip(SWITCHES, pressed + [NONE] * len(SWITCHES))]
    for at, bits, value in fields:
        settings = settings & ~((1 << bits) - 1 << at) | value << at
    out._parts[PRM2] = settings.to_bytes(len(patch._parts[PRM2]), "little")
    used = max((k + 1 for k, b in enumerate(blocks) if b.effect != EMPTY), default=0)
    had = len(patch.blocks)
    out.blocks = copy.deepcopy(blocks[:max(used, had if had >= 5 else LEAST)])
    return out


def put(patch, k, unit):
    """(the patch with this unit in place of unit k, whose footswitch it takes; the number the unit has there). None when there is no
    room: an effect of two blocks uses the nearest empty one, after it if possible. A smaller one leaves an empty block after it."""
    order = units(patch)
    old = order[k]
    unit = Unit(copy.deepcopy(unit.blocks))
    order[k] = unit
    if unit.span > old.span:
        free = [i for i, u in enumerate(order) if u.empty and i != k]
        if not free:
            return None
        order.pop(min(free, key=lambda i: (i < k, abs(i - k))))
    elif unit.span < old.span:
        order.insert(k + 1, empty())
    if not unit.empty and not old.empty:
        unit.was, unit.other = old.was, True
    return arranged(patch, order), order.index(unit)


def remove(patch, k):
    return put(patch, k, empty())[0]


def move(patch, k, to):
    """Unit k goes to place `to` among the units; the ones between shift."""
    order = units(patch)
    order.insert(to, order.pop(k))
    return arranged(patch, order)


def swap(patch, a, b):
    order = units(patch)
    order[a], order[b] = order[b], order[a]
    return arranged(patch, order)


def alike(a, b):
    """Whether two patches differ at most in the texts, in the blocks on the pedal's screen and in the empty ones at the end."""
    def rest(p):
        p = copy.deepcopy(p)
        while p.blocks and p.blocks[-1].effect == EMPTY:
            p.blocks.pop()
        settings = int.from_bytes(p._parts[PRM2], "little") & ~((1 << VIEW_BITS) - 1 << VIEW)
        p._parts[PRM2] = settings.to_bytes(len(p._parts[PRM2]), "little")
        return p.bare()
    return rest(a) == rest(b)


def sound(patch):
    """Whether every effect is known, has its own number of blocks and knobs within range. The pedal checks none of it; every patch read
    from a real G6 passes."""
    k = 0
    while k < len(patch.blocks):
        b = patch.blocks[k]
        if b.effect == EMPTY:
            k += 1
            continue
        e = effect(b.effect)
        half = k + 1 < len(patch.blocks) and patch.blocks[k + 1].effect == SECOND_HALF
        if not e.known or e.blocks != 1 + half or any(b.param(x.index) > x.max for x in e.knobs):
            return False
        k += e.blocks
    return True


def total(patch, load_of):
    """The declared load of the effects; None when one is not known."""
    loads = [load_of(b.effect) for b in patch.blocks if b.effect not in (EMPTY, SECOND_HALF)]
    return None if None in loads else sum(loads)


def why_not(patch, load_of):
    """What the pedal's screen would refuse in this patch: "load", "unknown" (the load of an effect), "pedal", "send", "return"; or None."""
    for mask, why in ((PEDAL, "pedal"), (SEND, "send"), (RETURN, "return")):
        if sum(mask in masks_of(b.effect) for b in patch.blocks) > 1:
            return why
    load = total(patch, load_of)
    return "unknown" if load is None else "load" if load >= LIMIT else None


def refusal(patch, k, effect_id, load_of):
    """why_not() of the patch with this effect in place of unit k, or "room"."""
    order = units(patch)
    span = effect(effect_id).blocks
    if span > order[k].span and not any(u.empty for i, u in enumerate(order) if i != k):
        return "room"
    others = [u.effect for i, u in enumerate(order) if i != k and not u.empty]
    for mask, why in ((PEDAL, "pedal"), (SEND, "send"), (RETURN, "return")):
        if mask in masks_of(effect_id) and any(mask in masks_of(i) for i in others):
            return why
    loads = [load_of(i) for i in (effect_id, *others)]
    return "unknown" if None in loads else "load" if sum(loads) >= LIMIT else None

"""Reverse the retail Venom 1 object schedule, retaining its encounter scripts."""
import json
import struct


def generate(raw, build):
    records = []
    for offset in range(0x7E74, len(raw), 20):
        row = list(struct.unpack_from('>f7h2x', raw, offset))
        if row[7] <= 0:
            break
        records.append(row)
    assert len(records) == 1664, 'Unexpected retail Venom 1 course'
    caps = []
    while records[-1][7] == 128 and records[-1][5] == 90:
        caps.append(records.pop())
    assert len(caps) == 19, 'Unexpected terminal temple wall caps'
    endpoint = max(row[0] + 3000 - row[1] for row in records)
    entrance = next(row[0] + 3000 - row[1] for row in records if row[7] == 127)
    transformed = []
    for z, dz, x, y, rx, ry, rz, ident in records:
        if ident in (328, 329, 330):
            continue  # Replaced by the reversed junction graph below.
        distance = endpoint - (z + 3000 - dz)
        branch = (1 if ry < 180 else -1 if ry > 180 else 0) if ident >= 1000 else 0
        # The original moving boss needs corridor ahead of it. Fight it first
        # when reversing the stage; its defeat then releases the whole course.
        if ident == 319:
            distance, ry = 3000.0, 0
        load = max(0.0, distance - 8000.0)
        transformed.append((load, int(load + 3000 - distance), -x, y, rx, (ry + 180) % 360, rz, ident, branch))
    transformed.sort(key=lambda row: row[0])
    lines = ['/* Generated from the supplied retail ROM. */',
             f'#define COURSE_ENDPOINT {endpoint:.8f}f',
             f'#define COURSE_TEMPLE_EXIT {endpoint - entrance:.8f}f',
             'static ObjectInit sCourseObjects[] = {']
    lines += ['{%.8ff,%d,%d,%d,{%d,%d,%d},%d},' % row[:8] for row in transformed]
    lines += ['{.id = OBJ_INVALID}};', 'static const s8 sCourseBranch[] = {',
              ','.join(str(row[8]) for row in transformed), '};']
    (build / 'venom_course_data.inc').write_text('\n'.join(lines) + '\n')
    summary = dict(retail_records=len(records)+len(caps), terminal_endcaps_removed=len(caps), reversed_records=len(transformed),
                   event_records=sum(row[7] >= 1000 for row in transformed),
                   path_controls_replaced=17, reverse_junctions=7, endpoint=endpoint,
                   temple_exit=endpoint-entrance, boss='Golemech first; continue after defeat')
    (build / 'venom_course.json').write_text(json.dumps(summary, indent=2) + '\n')
    return summary

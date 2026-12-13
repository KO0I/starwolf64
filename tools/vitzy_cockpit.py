"""Fit the Vitzy fighter's cockpit to the opening in Bill's original hull."""
import re
import struct

import numpy as np

from build_wolfen import END, ROOT, commands, crc64, transform
from site_character_kami import append_accessor
from vitzy_fighter import BILL_FIT, PREFIX


# The native renderer also uses these origins for the pilot and animated glass.
MOUNT = {name: float(value) for name, value in re.findall(
    r'#define VITZY_(\w+) \((-?[\d.]+)f\)', (ROOT / 'include/assets/vitzy_fighter.h').read_text())}


def glass_fit():
    fit = np.diag([.7, .5, .75, 1.])
    fit[:3, 3] = [0., MOUNT['HINGE_Y'], MOUNT['HINGE_Z']]
    return fit


def fitted_vertices(data, offset, order, matrix):
    return [np.rint(transform(matrix, struct.unpack_from('>3h', data, offset + 16*i))) for i in order]


def glass_rim(fighter, glass):
    return fitted_vertices(fighter.original_arwing, 0x19548, (4, 0, 1, 2, 3, 7), glass)


def add_interior(glb, fighter, glass):
    """Add the sill, enclosed well and beveled seatback behind the pilot."""
    outer = fitted_vertices(fighter.original_allies, 0xC3D0, (3, 1, 2, 0), BILL_FIT)
    rim = glass_rim(fighter, glass)
    corners = outer + rim
    sill_faces = [(0, 1, 5), (0, 5, 4), (1, 2, 6), (2, 7, 6), (6, 5, 1),
                  (2, 3, 8), (2, 8, 7), (3, 0, 9), (0, 4, 9), (9, 8, 3)]
    colors = {'Cockpit sill': (.30, .27, .33), 'Cockpit well': (.11, .16, .22),
              'Seat backing': (.26, .35, .45), 'Seat bevel': (.50, .60, .69)}
    surfaces = {name: [] for name in colors}

    def polygon(material, points):
        for i in range(1, len(points)-1):
            surfaces[material].append((points[0], points[i], points[i+1]))

    for face in sill_faces:
        polygon('Cockpit sill', [corners[i] for i in face])
    floor = [(-2, -5, -11), (2, -5, -11), (5, -4, -27),
             (2, -3, -33), (-2, -3, -33), (-5, -4, -27)]
    for i in range(len(rim)):
        polygon('Cockpit well', [rim[i-1], rim[i], floor[i], floor[i-1]])
    polygon('Cockpit well', floor)

    # Three octagonal profiles make the backrest readable underneath the glass
    # from both the front and the side. The face stops behind Vitzy's ears.
    rear = [(-2,-3), (2,-3), (3,0), (3,2), (2,5), (-2,5), (-3,2), (-3,0)]
    shell = [(-3,-3), (3,-3), (4,0), (4,2), (2,6), (-2,6), (-4,2), (-4,0)]
    cushion = [(-2,-2), (2,-2), (3,0), (3,2), (1,5), (-1,5), (-3,2), (-3,0)]
    rear, shell, cushion = [[(x,y,z) for x,y in profile] for z,profile in
                            ((-33,rear), (-32,shell), (-31,cushion))]
    for i in range(len(shell)):
        polygon('Seat backing', [rear[i-1], rear[i], shell[i], shell[i-1]])
        finish = 'Seat bevel' if 3 <= i <= 7 else 'Seat backing'
        polygon(finish, [shell[i-1], shell[i], cushion[i], cushion[i-1]])
    polygon('Seat backing', rear[::-1])
    polygon('Cockpit well', [cushion[i] for i in (0, 1, 2, 3, 6, 7)])
    polygon('Seat backing', [cushion[i] for i in (3, 4, 5, 6)])

    primitives = []
    for name, faces in surfaces.items():
        positions = np.asarray(faces, dtype=float).reshape(-1, 3)
        triangles = positions.reshape(-1, 3, 3)
        normals = np.cross(triangles[:,1]-triangles[:,0], triangles[:,2]-triangles[:,0])
        normals /= np.linalg.norm(normals, axis=1)[:,None]
        attributes = {'POSITION': append_accessor(glb, positions, 'VEC3'),
                      'NORMAL': append_accessor(glb, normals.repeat(3, axis=0), 'VEC3'),
                      'TEXCOORD_0': append_accessor(glb, np.zeros((len(positions), 2)), 'VEC2')}
        material = len(glb.doc['materials'])
        glb.doc['materials'].append({'name': name,
                                     'pbrMetallicRoughness': {'baseColorFactor': [*colors[name], 1.]}})
        primitives.append({'attributes': attributes, 'material': material})
    mesh = len(glb.doc['meshes'])
    glb.doc['meshes'].append({'primitives': primitives})
    index = len(glb.doc['nodes'])
    glb.doc['nodes'].append({'name': 'Fitted cockpit interior', 'mesh': mesh})
    return index


def canopy_display(fighter, source, glass, hinged):
    """Loft the retail glass and reflection over the same rounded, six-edged rim."""
    setup = []
    for op, arg in commands(fighter.original_arwing, source):
        if op >> 24 == 4:
            break
        if op >> 24 == 0xFD:
            address, texture = fighter.texture('ast_arwing', arg)
            key = crc64(texture)
            setup.extend([((op & 0xFFFFFF) | 0x20000000, address), (key >> 32, key & 0xFFFFFFFF)])
        else:
            setup.append((op, arg))
    if op != 0x0400289F:
        raise ValueError('Unexpected retail Arwing canopy vertex load')
    uv = np.array([struct.unpack_from('>2h', fighter.original_arwing, (arg & 0xFFFFFF)+16*i+8)
                   for i in range(10)])
    points = glass_rim(fighter, glass)
    rows = [[0, 1]]
    for z, width, shoulder, crown in ((-15,3,2,3), (-21,3,5,7), (-26,4,7,9), (-30,3,8,9)):
        rows.append(list(range(len(points), len(points)+3)))
        points.extend([(-width, shoulder, z), (0, crown, z), (width, shoulder, z)])
    rows.append([4, 3])
    side_centers = [len(points), len(points)+1]
    points.extend([(-5, 4, -27), (5, 4, -27)])
    points = np.asarray(points, dtype=int)

    # The original has a central windscreen and two side panes, each with its
    # own UV island. Keep every rim UV and interpolate within its original pane.
    def mix(a, b, t):
        return a + t * (b-a)

    def distance(i):
        return (points[i,2]-points[0,2]) / (points[4,2]-points[0,2])

    roof_uv = {}
    for row in rows:
        for i, u in zip(row, np.linspace(0, 1, len(row))):
            roof_uv[i] = mix(mix(uv[4], uv[5], u), mix(uv[3], uv[6], u), distance(i))
    a, b = rows[0]; l, c, r = rows[1]
    top = [(a,b,c), (b,r,c), (a,c,l)]
    for (l,c,r), (ll,cc,rr) in zip(rows[1:-2], rows[2:-1]):
        top.extend([(l,c,cc), (l,cc,ll), (c,r,rr), (c,rr,cc)])
    l, c, r = rows[-2]; a, b = rows[-1]
    top.extend([(a,c,b), (b,c,r), (a,l,c)])
    panes = [(roof_uv, top)]
    for col, edge, center, front, middle, back in ((0,5,side_centers[0],8,7,9), (-1,2,side_centers[1],0,1,2)):
        border = [row[col] for row in rows] + [edge]
        coords = {i: mix(uv[front], uv[back], distance(i)) for i in border[:-1]}
        coords[edge] = uv[middle]
        coords[center] = mix(mix(uv[front], uv[back], distance(center)), uv[middle], .5)
        panes.append((coords, [(border[j-1], border[j], center) for j in range(len(border))]))

    normals = np.zeros(points.shape)
    for _, faces in panes:
        for j, (a,b,c) in enumerate(faces):
            normal = np.cross(points[b]-points[a], points[c]-points[a])
            if normal[1] < 0:
                normal = -normal
                faces[j] = (a,c,b)
            if normal[1] == 0:
                raise ValueError('Collapsed canopy facet')
            normals[[a,b,c]] += normal
    normals = np.rint(127 * normals / np.linalg.norm(normals, axis=1)[:,None]).astype(int)
    if hinged:
        points = points - np.rint(glass[:3,3]).astype(int)
    header = fighter.base.read('ast_arwing/ast_arwing_seg3_vtx_19548')[:64]
    for panel, (coords, faces) in enumerate(panes):
        slots = {i: j for j, i in enumerate(coords)}
        values = [(*points[i], 0, *np.rint(texel).astype(int), *normals[i], 0) for i, texel in coords.items()]
        path = PREFIX + f'vertices/canopy_{source:x}_{"hinged" if hinged else "closed"}_{panel}'
        fighter.resources[path] = header + struct.pack('<I', len(values)) + b''.join(
            struct.pack('<hhhHhhbbbB', *v) for v in values)
        key = crc64(path)
        setup.extend([(0x32000000 | len(values)<<12 | len(values)<<1, 0), (key>>32, key&0xFFFFFFFF)])
        triangles = [sum(slots[i]*2 << shift for i,shift in zip(face, (16,8,0))) for face in faces]
        for j in range(0, len(triangles)-1, 2):
            setup.append((0xB1000000 | triangles[j], triangles[j+1]))
        if len(triangles) % 2:
            setup.append((0xBF000000, triangles[-1]))
    return setup + [END]

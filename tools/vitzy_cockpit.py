"""Fit the Vitzy fighter's cockpit to the opening in Bill's original hull."""
import re
import struct

import numpy as np

from build_wolfen import ROOT, transform
from site_character_kami import append_accessor
from vitzy_fighter import BILL_FIT


# The native renderer also uses these origins for the pilot and animated glass.
MOUNT = {name: float(value) for name, value in re.findall(
    r'#define VITZY_(\w+) \((-?[\d.]+)f\)', (ROOT / 'include/assets/vitzy_fighter.h').read_text())}


def glass_fit():
    fit = np.diag([.7, .5, .75, 1.])
    fit[:3, 3] = [0., MOUNT['HINGE_Y'], MOUNT['HINGE_Z']]
    return fit


def add_sill(glb, fighter, glass):
    """Join the four original fuselage corners to the six edges of the Arwing canopy."""
    def vertices(data, offset, order, matrix):
        return [np.rint(transform(matrix, struct.unpack_from('>3h', data, offset + 16*i))) for i in order]

    outer = vertices(fighter.original_allies, 0xC3D0, (3, 1, 2, 0), BILL_FIT)
    inner = vertices(fighter.original_arwing, 0x19548, (4, 0, 1, 2, 3, 7), glass)
    corners = outer + inner
    faces = [(0, 1, 5), (0, 5, 4), (1, 2, 6), (2, 7, 6), (6, 5, 1),
             (2, 3, 8), (2, 8, 7), (3, 0, 9), (0, 4, 9), (9, 8, 3)]
    positions, normals = [], []
    for a, b, c in faces:
        p, q, r = corners[a], corners[b], corners[c]
        norm = np.cross(q-p, r-p)
        positions.extend((p, q, r))
        normals.extend([norm / np.linalg.norm(norm)] * 3)
    attributes = {'POSITION': append_accessor(glb, positions, 'VEC3'),
                  'NORMAL': append_accessor(glb, normals, 'VEC3'),
                  'TEXCOORD_0': append_accessor(glb, [(0., 0.)]*len(positions), 'VEC2')}
    material = len(glb.doc['materials'])
    glb.doc['materials'].append({'name': 'Cockpit sill',
                                 'pbrMetallicRoughness': {'baseColorFactor': [.30, .27, .33, 1.]}})
    mesh = len(glb.doc['meshes'])
    glb.doc['meshes'].append({'primitives': [{'attributes': attributes, 'material': material}]})
    index = len(glb.doc['nodes'])
    glb.doc['nodes'].append({'name': 'Cockpit sill', 'mesh': mesh})
    return index

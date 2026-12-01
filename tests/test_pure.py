"""Fast checks of the motion-certificate search that need no Lean."""
import trimesh

from toys import motion


def boxes(dx):
    a, b = trimesh.creation.box((10, 10, 10)), trimesh.creation.box((10, 10, 10))
    b.apply_translation((dx, 0, 0))
    return motion.to_um(a), motion.to_um(b)


def test_certificates_found_by_search_are_always_valid():
    for dx in (10.1, 11, 14, 20):
        for end in ((0, 0, 50000), (-30000, 7000, 100), (0, 900, 0)):
            m = motion.search(*boxes(dx), (0, 0, 0), end)
            assert m is not None and motion.chk(m)


def test_blocked_motion_gets_no_valid_certificate():
    for dx, end in ((12, (30000, 0, 0)), (12, (2100, 0, 0)), (5, (0, 0, 50000)), (14, (9000, 9000, 0))):
        m = motion.search(*boxes(dx), (0, 0, 0), end)
        assert m is None or not motion.chk(m)


def test_rotated_neighbours_need_the_exact_leaf_test():
    a = trimesh.creation.icosphere(2, 10)
    b = trimesh.creation.icosphere(2, 10.2)
    b.invert()
    c = motion.search(motion.to_um(a), motion.to_um(b), (0, 0, 0), (20, 10, 0))
    assert c is not None and motion.chk(c)

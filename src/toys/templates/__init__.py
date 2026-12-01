"""Template registry."""
from ..models import Template
from .gear_name_wall import GearNameWall
from .interlocking_discs import InterlockingDiscs
from .name_puzzle import NamePuzzle
from .permanence_box import PermanenceBox
from .ring_stacker import RingStacker
from .shape_sorter import ShapeSorter

TEMPLATES: dict[str, Template] = {t.id: t for t in (
    InterlockingDiscs(), RingStacker(), PermanenceBox(), ShapeSorter(), NamePuzzle(), GearNameWall())}

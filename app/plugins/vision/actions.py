"""Vision plugin registration; old reactions remain loadable, not offered as new actions."""
from dataclasses import replace
from .pixel_detection import ACTIONS as PIXEL_ACTIONS
from .image_detection import ACTIONS as IMAGE_ACTIONS
from .reactions import ACTIONS as LEGACY_REACTIONS
from .circuits import ACTIONS as CIRCUITS
API_VERSION=1
ACTIONS=PIXEL_ACTIONS+IMAGE_ACTIONS+CIRCUITS+tuple(replace(s,label=None) for s in LEGACY_REACTIONS)

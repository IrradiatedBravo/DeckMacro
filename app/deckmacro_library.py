"""Named, linked JSON macros. No device or GUI operations."""
import copy
import json
import os
from pathlib import Path
import re
import tempfile
from dataclasses import dataclass, field
from deckmacro_core import MAX_EVENTS

CALL = 'macro.call'
MAX_DEPTH = 16
MAX_FILE_BYTES = 32 * 1024 * 1024

def validate_name(name):
    if not isinstance(name, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9 _-]{0,79}', name) or name != name.strip():
        raise ValueError('Module name: 1–80 letters, numbers, spaces, underscores or hyphens.')
    return name

def read_macro(path):
    with Path(path).open('rb') as f:
        data = f.read(MAX_FILE_BYTES + 1)
    if len(data) > MAX_FILE_BYTES:
        raise ValueError('Macro file is too large.')
    return json.loads(data)

@dataclass
class Plan:
    actions: list
    children: dict = field(default_factory=dict)

    def all_actions(self):
        for i, a in enumerate(self.actions):
            yield a
            if i in self.children:
                yield from self.children[i].all_actions()

class MacroLibrary:
    def __init__(self, root=None):
        default = Path(os.environ.get('XDG_DATA_HOME', str(Path.home() / '.local/share'))) / 'deckmacro' / 'macros'
        self.root = Path(root) if root is not None else default

    def path(self, name):
        return self.root / (validate_name(name) + '.json')

    def names(self):
        names = []
        for p in self.root.glob('*.json'):
            try:
                if p.is_file(): names.append(validate_name(p.stem))
            except ValueError:
                pass
        return sorted(names, key=str.casefold)

    def load(self, name):
        try:
            return read_macro(self.path(name))
        except FileNotFoundError as exc:
            raise ValueError(f'Macro module not found: {name}') from exc

    def compile(self, actions, registry, *, root_name=None, overrides=None):
        """Validate and snapshot the complete call tree before creating devices."""
        cache = dict(overrides or {})
        budget = 0
        def build(source, stack):
            nonlocal budget
            if len(stack) > MAX_DEPTH:
                raise ValueError(f'Macro nesting exceeds {MAX_DEPTH} levels.')
            # Check before copying. Count recorded events across all invocations.
            registry.validate(source)
            budget += len(source)
            for action in source:
                if action['type'] == 'recorded':
                    budget += sum(len(f['events']) + ('position' in f) for f in action['frames'])
            if budget > MAX_EVENTS:
                raise ValueError('Expanded macro exceeds the action/event budget.')
            plan = Plan(copy.deepcopy(source))
            for i, action in enumerate(plan.actions):
                if action['type'] != CALL: continue
                name = validate_name(action['name'])
                if name in stack:
                    raise ValueError('Recursive macro call: ' + ' → '.join((*stack, name)))
                if name not in cache:
                    cache[name] = self.load(name)
                try:
                    plan.children[i] = build(cache[name], (*stack, name))
                except (ValueError, KeyError, TypeError) as exc:
                    raise ValueError(f'Module {name}: {exc}') from exc
            return plan
        return build(actions, (validate_name(root_name),) if root_name else ())

    def save(self, name, actions, registry, *, overwrite=False):
        path = self.path(name)
        self.compile(actions, registry, root_name=name, overrides={name: actions})
        self.root.mkdir(parents=True, exist_ok=True)
        # Atomic replace; never overwrite an existing module without consent.
        fd, temporary = tempfile.mkstemp(prefix='.macro-', suffix='.tmp', dir=self.root)
        try:
            with os.fdopen(fd, 'w', encoding='utf-8') as f:
                json.dump(actions, f, indent=2, allow_nan=False)
                f.write('\n')
                if f.tell() > MAX_FILE_BYTES:
                    raise ValueError('Macro file is too large.')
            if overwrite:
                os.replace(temporary, path)
            else:
                try:
                    os.link(temporary, path)
                except FileExistsError as exc:
                    raise FileExistsError(f'Module already exists: {name}') from exc
        finally:
            Path(temporary).unlink(missing_ok=True)
        return path

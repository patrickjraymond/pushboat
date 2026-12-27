"""No file gives one name to two things. The later one wins without a word, and what uses the first then means something else."""
import ast
import unittest
from collections import Counter
from pathlib import Path

HERE = Path(__file__).parents[1]


def twice(tree):
    """The names that a file, or a class in it, defines more than once."""
    for scope in [tree, *(node for node in ast.walk(tree) if isinstance(node, ast.ClassDef))]:
        names = Counter()
        for node in scope.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                names[node.name] += not node.decorator_list  # a property and its setter have one name
            elif isinstance(node, (ast.Assign, ast.AnnAssign)):
                used = {one.id for one in ast.walk(node) if isinstance(one, ast.Name) and isinstance(one.ctx, ast.Load)}
                for target in getattr(node, "targets", None) or [node.target]:  # one that is made from itself is still that thing
                    names.update(one.id for one in ast.walk(target) if isinstance(one, ast.Name) and isinstance(one.ctx, ast.Store) and one.id not in used)
        yield from (name for name, n in names.items() if n > 1)


class Names(unittest.TestCase):
    def test_no_file_gives_one_name_to_two_things(self):
        found = {str(file.relative_to(HERE)): names for folder in ("pushboat", "tests") for file in sorted((HERE / folder).rglob("*.py"))
                 if (names := list(twice(ast.parse(file.read_text(encoding="utf-8")))))}
        self.assertEqual(found, {})

    def test_it_sees_one_that_is_there_twice(self):
        self.assertEqual(list(twice(ast.parse("A = E = 1\nclass B:\n    c = 2\n    def c(self): pass\nA, D = 3, 4\nE = E + 1\n"))), ["A", "c"])


if __name__ == "__main__":
    unittest.main()

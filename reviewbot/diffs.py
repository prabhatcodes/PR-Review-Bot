import re
import subprocess
from dataclasses import dataclass, field

HUNK_HEADER = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


@dataclass
class Hunk:
    path: str
    new_start: int
    lines: list[str] = field(default_factory=list)
    added: set[int] = field(default_factory=set)

    @property
    def line_count(self) -> int:
        return len(self.lines)

    def render(self) -> str:
        return "\n".join(self.lines)


def git_diff(base: str, head: str = "HEAD", context: int = 15) -> str:
    proc = subprocess.run(
        ["git", "diff", f"-U{context}", base, head],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return proc.stdout


def parse_diff(diff_text: str) -> list[Hunk]:
    hunks: list[Hunk] = []
    path = None
    hunk = None
    new_line = 0

    for line in diff_text.splitlines():
        if hunk is not None:
            if line.startswith("+"):
                hunk.lines.append(line)
                hunk.added.add(new_line)
                new_line += 1
                continue
            if line.startswith("-"):
                hunk.lines.append(line)
                continue
            if line.startswith(" ") or line == "":
                hunk.lines.append(line)
                new_line += 1
                continue
            if line.startswith("\\"):
                hunk.lines.append(line)
                continue
            hunk = None

        if line.startswith("+++ "):
            target = line[4:].strip()
            if target == "/dev/null":
                path = None
            elif target.startswith("b/"):
                path = target[2:]
            else:
                path = target
            continue

        match = HUNK_HEADER.match(line)
        if match and path:
            new_line = int(match.group(3))
            hunk = Hunk(path=path, new_start=new_line, lines=[line])
            hunks.append(hunk)

    return hunks

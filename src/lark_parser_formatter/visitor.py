"""CST Visitor for formatting Lark grammars."""

from lark import Token, Tree
from lark.visitors import Interpreter

from .alignment import AlignmentManager
from .comments import CommentStash
from .config import FormatterConfig
from .directives import DirectivePlanner, _SyntheticMultiImport


class LarkFormatterVisitor(Interpreter):
    def __init__(self, config: FormatterConfig, comments: CommentStash):
        self.config = config
        self.comments = comments
        self.alignment = AlignmentManager(config)
        self.output: list[str] = []
        self.current_indent = 0

        self.is_dry_run = False
        self.force_single_line = False
        self.is_root_rule_expansions = False
        self.target_first_token_col = 0
        self.last_node_end_line = 0

        # Per-node colon column (populated in format())
        self.group_colon_col: dict[int, int] = {}
        # Global fallback colon column
        self.colon_col = 0

        # Alias alignment – set per _format_definition call
        self.current_label_col = 0

        self.rule_names: list[str] = []
        # skip next _enforce_min_empty_lines call (used by _visit_ordered)
        self._skip_enforce: bool = False
        # track consecutive %ignore nodes to suppress blank lines between them
        self._last_was_ignore: bool = False
        # track previous import path for same-path grouping (no blank between same path)
        self._last_import_path: str | None = None

    # ------------------------------------------------------------------
    # Public entry point
    # ------------------------------------------------------------------

    def format(self, tree: Tree) -> str:
        # Build per-node colon alignment groups
        self.group_colon_col = self.alignment.build_group_colon_cols(tree.children)
        # Global colon_col used for dry-run visitors
        self._collect_rule_names(tree)
        self.colon_col = self.alignment.calculate_colon_column(self.rule_names)

        # Re-order directives according to config
        planner = DirectivePlanner(self.config)
        ordered_children = planner.plan(tree)

        self._visit_ordered(ordered_children)

        for c in self.comments.get_remaining():
            self._emit_comment_text(c.text)

        return "".join(self.output)

    def _visit_ordered(self, children: list) -> None:
        """Visit a pre-ordered list of nodes/sentinels."""
        prev_end_line: int = 0
        for child in children:
            if child is None:
                # blank-line sentinel between import groups
                self._enforce_min_empty_lines()
                self._last_import_path = None  # reset so next import gets a blank line
                prev_end_line = 0
                continue
            if isinstance(child, _SyntheticMultiImport):
                self._format_synthetic_multi_import(child)
                self._last_import_path = None
                prev_end_line = 0
                continue
            if isinstance(child, Tree):
                # Preserve source blank-line gaps for rule/token nodes
                if child.data in ("rule", "token") and prev_end_line:
                    node_start = getattr(child.meta, "line", 0)
                    if node_start and node_start > prev_end_line:
                        source_gap = node_start - prev_end_line - 1
                        max_gap = getattr(self.config, "max_empty_lines_to_keep", 1)
                        gap = min(source_gap, max_gap)
                        # Emit the full desired gap (min + extra) and then
                        # tell _format_definition to skip its own enforcement
                        min_e = getattr(self.config, "min_empty_lines", 1)
                        desired = max(min_e, gap)
                        # Count current trailing newlines
                        tail = "".join(self.output[-5:])
                        current_nl = len(tail) - len(tail.rstrip("\n"))
                        to_add = max(0, desired + 1 - current_nl)
                        if to_add:
                            self.write("\n" * to_add)
                        self._skip_enforce = True
                self.visit(child)
                prev_end_line = getattr(child.meta, "end_line", 0)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def get_current_column(self) -> int:
        col = 0
        for chunk in reversed(self.output):
            idx = chunk.rfind("\n")
            if idx != -1:
                col += len(chunk) - idx - 1
                break
            col += len(chunk)
        return col

    def _collect_rule_names(self, tree: Tree) -> None:
        for child in tree.children:
            if isinstance(child, Tree):
                if child.data in ("rule", "token"):
                    name_token = child.children[0]
                    if isinstance(name_token, Token):
                        self.rule_names.append(name_token.value)
                    elif isinstance(name_node := name_token, Tree) and name_node.children:
                        first = name_node.children[0]
                        if isinstance(first, Token):
                            self.rule_names.append(first.value)
                self._collect_rule_names(child)

    def write(self, text: str) -> None:
        self.output.append(text)

    def write_indent(self) -> None:
        if getattr(self.config, "use_tab", False):
            tabs = self.current_indent // getattr(self.config, "indent_width", 4)
            self.write("\t" * tabs)
        else:
            self.write(" " * self.current_indent)

    def _enforce_min_empty_lines(self) -> None:
        if not self.output or self.is_dry_run:
            return
        if self._skip_enforce:
            self._skip_enforce = False
            return

        min_empty = getattr(self.config, "min_empty_lines", 1)
        if min_empty < 0:
            return

        trailing_text = "".join(self.output[-5:])
        newlines = len(trailing_text) - len(trailing_text.rstrip("\n"))

        required_newlines = min_empty + 1
        if newlines < required_newlines:
            self.write("\n" * (required_newlines - newlines))

    # ------------------------------------------------------------------
    # Comment helpers
    # ------------------------------------------------------------------

    def _emit_comment_text(self, text: str) -> None:
        """Normalise and emit a comment line (with indentation)."""
        text = text.strip()
        if text.startswith("//"):
            clean = text[2:].strip()
        elif text.startswith("#"):
            clean = text[1:].strip()
        else:
            clean = text
        style = getattr(self.config, "comment_style", "//")
        self.write_indent()
        self.write(f"{style} {clean}\n" if clean else f"{style}\n")

    def handle_comments(self, line: int) -> None:
        if self.is_dry_run:
            return
        for c in self.comments.get_comments_before_line(line):
            self._emit_comment_text(c.text)

    def handle_inline_comment(self, line: int) -> None:
        if not line or self.is_dry_run:
            return
        c = self.comments.get_inline_comment(line)
        if c:
            text = c.text.strip()
            if text.startswith("//"):
                clean = text[2:].strip()
            elif text.startswith("#"):
                clean = text[1:].strip()
            else:
                clean = text
            style = getattr(self.config, "comment_style", "//")

            if getattr(self.config, "align_trailing_comments", False):
                target = getattr(self.config, "column_limit", 80)
                current = self.get_current_column()
                pad = max(1, target - current + 1)
                self.write(" " * pad + f"{style} {clean}")
            else:
                self.write(f"  {style} {clean}")

    def _lift_or_inline_comment(self, line: int) -> bool:
        """Promote inline comments to leading block comments if configured.

        If lift_inline_comments is True and there is an inline comment on
        *line*, emit it as a leading block comment on the current output
        position and return True. Otherwise return False (caller should
        use handle_inline_comment instead).
        """
        if not line or self.is_dry_run:
            return False
        if not getattr(self.config, "lift_inline_comments", True):
            return False
        c = self.comments.get_inline_comment(line)
        if c:
            self._emit_comment_text(c.text)
            return True
        return False

    # ------------------------------------------------------------------
    # Rule / token formatting
    # ------------------------------------------------------------------

    def rule(self, tree: Tree) -> None:
        """Format a parser rule."""
        self._format_definition(tree)

    def token(self, tree: Tree) -> None:
        """Format a terminal definition."""
        self._format_definition(tree)

    def ignore(self, tree: Tree) -> None:
        """Format %ignore directive."""
        # Between consecutive ignores (when group_ignores=True) we want NO
        # blank line.  We only enforce the min blank line before the FIRST
        # ignore in a group (i.e. when the previous node was not also an ignore).
        if not (self.config.group_ignores and self._last_was_ignore):
            self._enforce_min_empty_lines()
        self._last_was_ignore = True
        end_line = getattr(tree.meta, "end_line", 0)
        if tree.meta.line:
            if getattr(self.config, "lift_inline_comments", True):
                self._lift_or_inline_comment(end_line)
            self.handle_comments(tree.meta.line)

        self.write("%ignore ")
        for child in tree.children[1:]:
            if isinstance(child, Tree):
                self.visit(child)
            elif isinstance(child, Token):
                self.write(child.value)
        if not getattr(self.config, "lift_inline_comments", True):
            self.handle_inline_comment(end_line)
        self.write("\n")

    # ------------------------------------------------------------------
    # Single-line / label helpers
    # ------------------------------------------------------------------

    def _check_single_line(self, name: str, expansions_children: list) -> tuple[bool, str]:
        temp_visitor = type(self)(self.config, self.comments)
        temp_visitor.is_dry_run = True
        temp_visitor.force_single_line = True
        temp_visitor.colon_col = getattr(self, "colon_col", 0)
        temp_visitor.target_first_token_col = getattr(self, "target_first_token_col", 0)

        for child in expansions_children:
            if isinstance(child, Tree):
                temp_visitor.visit(child)
            elif isinstance(child, Token):
                if getattr(child, "value", "") == "|":
                    temp_visitor.write(" | ")
                else:
                    temp_visitor.write(getattr(child, "value", ""))

        content = "".join(temp_visitor.output)
        if "\n" in content:
            return False, ""

        limit = getattr(self.config, "column_limit", 100) * (2 / 3)
        offset = len(name) + 3 if name else self.get_current_column()
        if offset + len(content) <= limit:
            return True, content
        return False, ""

    def _calculate_max_label_column(self, name: str, expansions_children: list) -> int:
        if not self.config.align_labels:
            return 0

        temp_visitor = type(self)(self.config, self.comments)
        temp_visitor.is_dry_run = True
        temp_visitor.colon_col = getattr(self, "colon_col", 0)
        temp_visitor.target_first_token_col = getattr(self, "target_first_token_col", 0)

        if self.config.align_colons == "hanging":
            temp_visitor.write(name + ": ")
        elif self.config.align_colons == "none":
            temp_visitor.write(name + ": ")
        else:
            padding = max(1, self.colon_col - len(name))
            temp_visitor.write(name + " " * padding + ": ")

        for child in expansions_children:
            temp_visitor.current_indent = getattr(self.config, "indent_width", 4)
            if isinstance(child, Tree):
                temp_visitor.visit(child)
            temp_visitor.current_indent = 0

        lines = "".join(temp_visitor.output).splitlines()
        max_col = 0
        for line in lines:
            if "->" in line:
                idx = line.find("->")
                if idx > max_col:
                    max_col = idx

        return max_col

    # ------------------------------------------------------------------
    # Core definition formatter
    # ------------------------------------------------------------------

    def _format_definition(self, tree: Tree) -> None:
        self._enforce_min_empty_lines()
        name_node = tree.children[0]
        if isinstance(name_node, Token):
            name = name_node.value
            line = name_node.line
        elif isinstance(name_node, Tree) and name_node.children:
            first_child = name_node.children[0]
            if isinstance(first_child, Token):
                name = first_child.value
                line = first_child.line
            else:
                name = ""
                line = getattr(
                    tree.meta,
                    "line",
                    getattr(getattr(name_node, "meta", None), "line", 0),
                )
        else:
            name = ""
            line = getattr(tree.meta, "line", getattr(getattr(name_node, "meta", None), "line", 0))

        end_line = getattr(tree.meta, "end_line", 0)

        # --- Comment lifting: if the rule's name line has a trailing comment and
        #     lift_inline_comments is on, emit it BEFORE the rule name.
        #     Only lift from the *first* line (rule name line), not from end_line,
        #     because end_line may point to a comment on an inner alternative which
        #     must be lifted just before that alternative by expansions().
        if line:
            self._lift_or_inline_comment(line)
            self.handle_comments(line)

        self.write(name)

        found_colon = False
        expansions_children = []
        for child in tree.children:
            if not found_colon:
                if isinstance(child, Token) and child.value == ":":
                    found_colon = True
                continue
            expansions_children.append(child)

        self.current_label_col = 0
        if expansions_children:
            self.current_label_col = self._calculate_max_label_column(name, expansions_children)

        is_single_line = False
        single_line_content = ""
        allow_short = getattr(self.config, "allow_short_rules_on_a_single_line", True)
        overrules = getattr(self.config, "single_line_overrules_hanging_colon", True)

        if allow_short and expansions_children:
            if getattr(self.config, "align_colons", "trailing") == "hanging" and not overrules:
                pass
            else:
                is_single_line, single_line_content = self._check_single_line(name, expansions_children)

        # Per-group colon column (falls back to global)
        node_colon_col = self.group_colon_col.get(id(tree), self.colon_col)

        if is_single_line:
            if self.config.align_colons in ("none", "hanging"):
                self.write(": ")
            else:
                # trailing: use alignment padding
                padding = max(1, node_colon_col - len(name))
                self.write(" " * padding + ": ")

            self.write(single_line_content)
            # For single-line rules always emit the trailing comment inline
            # (lift mode only applies to multi-line alternatives).
            self.handle_inline_comment(end_line)
            self.write("\n")
            return

        if self.config.align_colons == "hanging":
            self.write(": ")
            self.target_first_token_col = len(name) + 2
        elif self.config.align_colons == "none":
            self.write(": ")
            self.target_first_token_col = len(name) + 2
        else:
            padding = max(1, node_colon_col - len(name))
            self.write(" " * padding + ": ")
            self.target_first_token_col = node_colon_col + 2

        for child in expansions_children:
            self.current_indent = getattr(self.config, "indent_width", 4)
            if isinstance(child, Token):
                if child.value == "|":
                    self.write("\n")
                    self.write_indent()
                    if getattr(self.config, "align_first_tokens", False):
                        target_col = getattr(self, "target_first_token_col", 0)
                        current_col = self.get_current_column()
                        pad = max(1, target_col - current_col - 1)
                        self.write("|" + " " * pad)
                    else:
                        self.write("| ")
                else:
                    self.write(child.value)
            elif isinstance(child, Tree):
                old_root = getattr(self, "is_root_rule_expansions", False)
                if child.data == "expansions":
                    self.is_root_rule_expansions = True
                self.visit(child)
                self.is_root_rule_expansions = old_root
            self.current_indent = 0

        # Trailing comment on the END of the last alternative.
        # When lift=False, always try to emit the inline comment at end_line.
        # (For single-source-line rules end_line==line, but the comment was NOT
        # consumed above so it must be rendered here.)
        # When lift=True the comment was lifted before the last | by expansions(),
        # and end_line != line check ensures we only attempt it for multiline rules.
        if not getattr(self.config, "lift_inline_comments", True):
            # Always try — get_inline_comment is a no-op if already consumed
            if end_line:
                self.handle_inline_comment(end_line)
        elif end_line and end_line != line:
            self._lift_or_inline_comment(end_line)
        self.write("\n")

    # ------------------------------------------------------------------
    # Expansions (inside rules)
    # ------------------------------------------------------------------

    def expansions(self, tree: Tree) -> None:
        is_single_line = getattr(self, "force_single_line", False)
        is_root = getattr(self, "is_root_rule_expansions", False)
        allow_blocks = getattr(self.config, "allow_short_blocks_on_a_single_line", True)

        if not is_single_line and allow_blocks and not is_root:
            is_single_line, _ = self._check_single_line("", tree.children)

        old_force = getattr(self, "force_single_line", False)
        self.force_single_line = is_single_line

        old_root = getattr(self, "is_root_rule_expansions", False)
        self.is_root_rule_expansions = False

        children = tree.children
        for i, child in enumerate(children):
            if isinstance(child, Token) and child.value.strip() == "|":
                if self.force_single_line:
                    self.write(" | ")
                else:
                    # The pipe token's .line is the line of the *preceding* content,
                    # not the line where the | appears.  Find the end_line of the
                    # NEXT expansion child to know which source line this alternative
                    # (and its inline comment) is on.
                    next_exp = None
                    for j in range(i + 1, len(children)):
                        if isinstance(children[j], Tree):
                            next_exp = children[j]
                            break
                    alt_line = getattr(getattr(next_exp, "meta", None), "end_line", 0) if next_exp is not None else 0

                    # In non-lift mode, do NOT emit the inline comment here.
                    # The inline comment for the rule's last alternative is
                    # handled in _format_definition AFTER all expansions are
                    # written, so that same-source-line rules (where all alts
                    # share the same line number) get the comment at the end.

                    self.write("\n")
                    if alt_line:
                        self.handle_comments(alt_line)

                    # Lift the inline comment from the upcoming alternative's line
                    # so it appears as an indented leading comment before the | .
                    if getattr(self.config, "lift_inline_comments", True):
                        if alt_line:
                            self._lift_inline_comment_as_leading(alt_line)

                    self.write_indent()
                    if getattr(self.config, "align_first_tokens", False):
                        target_col = getattr(self, "target_first_token_col", 0)
                        current_col = self.get_current_column()
                        pad = max(1, target_col - current_col - 1)
                        self.write("|" + " " * pad)
                    else:
                        self.write("| ")
            elif isinstance(child, Tree):
                self.visit(child)

        self.force_single_line = old_force
        self.is_root_rule_expansions = old_root

    def _lift_inline_comment_as_leading(self, line: int) -> None:
        """Emit the inline comment on *line* as an indented leading comment."""
        if not line or self.is_dry_run:
            return
        c = self.comments.get_inline_comment(line)
        if c:
            self._emit_comment_text(c.text)

    # ------------------------------------------------------------------
    # Alias / expr / expansion
    # ------------------------------------------------------------------

    def alias(self, tree: Tree) -> None:
        for child in tree.children:
            if getattr(child, "value", "") == "->":
                col = getattr(self, "current_label_col", 0)
                if isinstance(col, int) and col > 0 and not getattr(self, "is_dry_run", False):
                    pad = max(1, col - self.get_current_column())
                    self.write(" " * pad + "-> ")
                else:
                    self.write(" -> ")
            elif isinstance(child, Tree):
                self.visit(child)
            elif isinstance(child, Token):
                self.write(child.value + " ")

    def expr(self, tree: Tree) -> None:
        for child in tree.children:
            if isinstance(child, Tree):
                self.visit(child)
            elif isinstance(child, Token):
                self.write(child.value)

    def expansion(self, tree: Tree) -> None:
        first = True
        for child in tree.children:
            if child is None:
                continue
            if not first:
                self.write(" ")
            if isinstance(child, Tree):
                self.visit(child)
            elif isinstance(child, Token):
                self.write(child.value)
            first = False

    # ------------------------------------------------------------------
    # Import directives
    # ------------------------------------------------------------------

    def multi_import(self, tree: Tree) -> None:
        from .directives import _get_import_path

        self._last_was_ignore = False
        path = _get_import_path(tree)
        same_path = getattr(self.config, "group_imports", True) and self._last_import_path == path
        if not same_path:
            self._enforce_min_empty_lines()
        self._last_import_path = path

        end_line = getattr(tree.meta, "end_line", 0)
        if getattr(tree.meta, "line", 0):
            if getattr(self.config, "lift_inline_comments", True):
                self._lift_or_inline_comment(end_line)
            self.handle_comments(tree.meta.line)
        self.write("%import ")
        for child in tree.children[1:]:
            if child is None:
                continue
            if isinstance(child, Tree):
                self.visit(child)
                if child.data == "import_path":
                    self.write(" ")
            elif isinstance(child, Token):
                self.write(child.value)
        if not getattr(self.config, "lift_inline_comments", True):
            self.handle_inline_comment(end_line)
        self.write("\n")

    def name_list(self, tree: Tree) -> None:
        for child in tree.children:
            if child is None:
                continue
            if isinstance(child, Token):
                if child.value == ",":
                    self.write(", ")
                else:
                    self.write(child.value)
            elif isinstance(child, Tree):
                self.visit(child)

    def _format_synthetic_multi_import(self, node: _SyntheticMultiImport) -> None:
        """Emit a collapsed %import path(A, B, ...) line."""
        self._enforce_min_empty_lines()
        symbols = ", ".join(node.symbols)
        self.write(f"%import {node.path} ({symbols})\n")

    # ------------------------------------------------------------------
    # Fallback / default
    # ------------------------------------------------------------------

    def __default__(self, tree: Tree) -> None:
        if tree.data == "import":
            from .directives import _get_import_path

            self._last_was_ignore = False
            path = _get_import_path(tree)
            same_path = getattr(self.config, "group_imports", True) and self._last_import_path == path
            if not same_path:
                self._enforce_min_empty_lines()
            self._last_import_path = path

            end_line = getattr(tree.meta, "end_line", 0)
            if getattr(tree.meta, "line", 0):
                if getattr(self.config, "lift_inline_comments", True):
                    self._lift_or_inline_comment(end_line)
                self.handle_comments(tree.meta.line)
            self.write("%import ")
            for child in tree.children[1:]:
                if child is None:
                    continue
                if isinstance(child, Tree):
                    self.visit(child)
                elif isinstance(child, Token):
                    if child.value == "->":
                        self.write(" -> ")
                    else:
                        self.write(child.value)
            if not getattr(self.config, "lift_inline_comments", True):
                self.handle_inline_comment(end_line)
            self.write("\n")
            return

        for child in tree.children:
            if isinstance(child, Tree):
                self.visit(child)
            elif isinstance(child, Token):
                if child.type == "_nl":
                    continue
                self.write(child.value)

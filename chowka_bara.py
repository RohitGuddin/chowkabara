#!/usr/bin/env python3
"""
Chowka Bara (Chowkabara / Ashta Chamma / Katte Mane)
A traditional Indian 5x5 cross-and-circle board game for 2 players.
Implemented entirely using the Python Standard Library.
"""

import os
import sys
import time
import random
from enum import Enum, auto
from typing import List, Tuple, Optional, Dict, Any


# ============================================================================
# ANSI Terminal Styling & Compatibility
# ============================================================================
class Style:
    """ANSI color and formatting helpers with auto-detection and fallback."""
    RESET = "\033[0m"
    BOLD = "\033[1m"
    DIM = "\033[2m"
    UNDERLINE = "\033[4m"

    # Foreground Colors
    BLACK = "\033[30m"
    RED = "\033[91m"
    GREEN = "\033[92m"
    YELLOW = "\033[93m"
    BLUE = "\033[94m"
    MAGENTA = "\033[95m"
    CYAN = "\033[96m"
    WHITE = "\033[97m"
    GRAY = "\033[90m"

    # Background Colors
    BG_BLUE = "\033[44m"
    BG_MAGENTA = "\033[45m"
    BG_DARK = "\033[100m"

    ENABLED = True

    @classmethod
    def init(cls) -> None:
        """Initialize terminal color support across Windows, macOS, and Linux."""
        # Check if output is a TTY and terminal supports colors
        is_tty = hasattr(sys.stdout, "isatty") and sys.stdout.isatty()
        if not is_tty or os.environ.get("NO_COLOR") or os.environ.get("TERM") == "dumb":
            cls.ENABLED = False
            return

        # On Windows, enable virtual terminal processing
        if os.name == "nt":
            try:
                import ctypes
                kernel32 = ctypes.windll.kernel32
                hStdOut = kernel32.GetStdHandle(-11)
                mode = ctypes.c_ulong()
                kernel32.GetConsoleMode(hStdOut, ctypes.byref(mode))
                mode.value |= 4  # ENABLE_VIRTUAL_TERMINAL_PROCESSING
                kernel32.SetConsoleMode(hStdOut, mode)
                cls.ENABLED = True
            except Exception:
                # Fallback on Windows if API call fails
                cls.ENABLED = False

    @classmethod
    def colorize(cls, text: str, *styles: str) -> str:
        """Apply styles if enabled, otherwise return plain text."""
        if not cls.ENABLED or not styles:
            return text
        prefix = "".join(styles)
        return f"{prefix}{text}{cls.RESET}"

    @classmethod
    def strip(cls, text: str) -> str:
        """Strip ANSI escape sequences to compute visual character length."""
        import re
        return re.sub(r"\033\[[0-9;]*m", "", text)

    @classmethod
    def visible_len(cls, text: str) -> int:
        """Return the visible length of a string ignoring ANSI codes."""
        return len(cls.strip(text))

    @classmethod
    def center_colored(cls, text: str, width: int) -> str:
        """Center a colored string within a field of fixed visual width."""
        vis = cls.visible_len(text)
        if vis >= width:
            return text
        pad_total = width - vis
        pad_left = pad_total // 2
        pad_right = pad_total - pad_left
        return (" " * pad_left) + text + (" " * pad_right)

    @classmethod
    def ljust_colored(cls, text: str, width: int) -> str:
        """Left-justify a colored string within a field of fixed visual width."""
        vis = cls.visible_len(text)
        if vis >= width:
            return text
        return text + (" " * (width - vis))


# ============================================================================
# Cowrie Shells (Kavade / Dice)
# ============================================================================
class CowrieShells:
    """Simulates 4 traditional cowrie shells used as dice."""

    NAMES = {
        1: ("Eka", "1 point"),
        2: ("Dwo", "2 points"),
        3: ("Theen", "3 points"),
        4: ("Chowka", "4 points - BONUS ROLL!"),
        8: ("Baara / Ashta", "8 points - BONUS ROLL!"),
    }

    @staticmethod
    def roll() -> Tuple[int, List[int], str, bool]:
        """
        Toss 4 cowrie shells.
        Each shell has 2 faces:
          1 = Mouth/Open face up
          0 = Back/Closed face up

        Score rules:
          1 Mouth up  -> 1 point
          2 Mouths up -> 2 points
          3 Mouths up -> 3 points
          4 Mouths up -> 4 points (Chowka) + Bonus turn!
          0 Mouths up -> 8 points (Baara / Ashta) + Bonus turn!
        """
        shells = [random.choice([0, 1]) for _ in range(4)]
        mouths_up = sum(shells)

        if mouths_up == 0:
            value = 8
            is_bonus = True
        elif mouths_up == 4:
            value = 4
            is_bonus = True
        else:
            value = mouths_up
            is_bonus = False

        name, desc = CowrieShells.NAMES[value]
        return value, shells, f"{name} ({desc})", is_bonus

    @staticmethod
    def render_shells(shells: List[int]) -> str:
        """Render beautiful ASCII graphics for the 4 cowrie shells."""
        # Top line
        top = "   ".join([" ___ "] * 4)

        # Middle line (mouth vs back)
        mid_parts = []
        for s in shells:
            if s == 1:
                mouth = Style.colorize("/ o \\", Style.YELLOW, Style.BOLD)
            else:
                mouth = Style.colorize("/###\\", Style.GRAY)
            mid_parts.append(mouth)
        mid = "   ".join(mid_parts)

        # Bottom line
        bot = "   ".join([" \\___/"] * 4)

        # Labels
        lbl_parts = []
        for i, s in enumerate(shells):
            status = Style.colorize("[OPEN]", Style.YELLOW) if s == 1 else Style.colorize("[BACK]", Style.GRAY)
            lbl_parts.append(f" #{i+1} {status}")
        lbl = "  ".join(lbl_parts)

        return f"  {top}\n  {mid}\n  {bot}\n  {lbl}"


# ============================================================================
# Token States & Game Entities
# ============================================================================
class TokenState(Enum):
    YARD = auto()    # Resting in player's home base / yard, waiting to enter
    ACTIVE = auto()  # On the board tracks (outer or inner loop)
    HOME = auto()    # Reached the winning center square (2, 2)


class Token:
    """Represents a single player's game piece (pawn)."""

    def __init__(self, player_id: int, token_num: int):
        self.player_id = player_id
        self.token_num = token_num
        self.name = f"P{player_id}-{token_num}"
        self.state = TokenState.YARD
        self.track_zone: str = "YARD"  # "YARD", "OUTER", "INNER", "HOME"
        self.track_index: int = -1     # Index within current zone
        self.coord: Optional[Tuple[int, int]] = None

    def reset(self) -> None:
        """Reset token to starting yard state."""
        self.state = TokenState.YARD
        self.track_zone = "YARD"
        self.track_index = -1
        self.coord = None

    def enter_board(self, start_coord: Tuple[int, int]) -> None:
        """Place token onto the starting square of the outer track."""
        self.state = TokenState.ACTIVE
        self.track_zone = "OUTER"
        self.track_index = 0
        self.coord = start_coord

    def move_to(self, zone: str, index: int, coord: Tuple[int, int]) -> None:
        """Move token to an active track location."""
        self.state = TokenState.ACTIVE
        self.track_zone = zone
        self.track_index = index
        self.coord = coord

    def reach_home(self, home_coord: Tuple[int, int]) -> None:
        """Mark token as having successfully reached Home."""
        self.state = TokenState.HOME
        self.track_zone = "HOME"
        self.track_index = 0
        self.coord = home_coord


class Player:
    """Represents one of the two players."""

    def __init__(self, player_id: int, name: str, start_coord: Tuple[int, int], color_style: str):
        self.id = player_id
        self.name = name
        self.start_coord = start_coord
        self.color_style = color_style
        self.tokens: List[Token] = [Token(player_id, i + 1) for i in range(4)]
        self.has_captured = False  # Prerequisite to enter inner ring
        self.total_rolls = 0
        self.total_captures = 0

    def reset(self) -> None:
        """Reset player state for a fresh game."""
        self.has_captured = False
        self.total_rolls = 0
        self.total_captures = 0
        for t in self.tokens:
            t.reset()

    @property
    def tokens_in_yard(self) -> List[Token]:
        return [t for t in self.tokens if t.state == TokenState.YARD]

    @property
    def tokens_active(self) -> List[Token]:
        return [t for t in self.tokens if t.state == TokenState.ACTIVE]

    @property
    def tokens_home(self) -> List[Token]:
        return [t for t in self.tokens if t.state == TokenState.HOME]

    def has_won(self) -> bool:
        """All 4 tokens have reached Home."""
        return len(self.tokens_home) == 4

    def colored_name(self) -> str:
        return Style.colorize(self.name, self.color_style, Style.BOLD)

    def colored_token_tag(self, token_num: int) -> str:
        return Style.colorize(f"P{self.id}-{token_num}", self.color_style, Style.BOLD)


# ============================================================================
# Move Representation
# ============================================================================
class Move:
    """Represents a potential or executed move for a specific token."""

    def __init__(
        self,
        token: Token,
        from_coord: Optional[Tuple[int, int]],
        to_coord: Tuple[int, int],
        target_zone: str,
        target_index: int,
        is_entry: bool = False,
        is_capture: bool = False,
        captured_tokens: Optional[List[Token]] = None,
        reaches_home: bool = False,
        enters_inner: bool = False,
    ):
        self.token = token
        self.from_coord = from_coord
        self.to_coord = to_coord
        self.target_zone = target_zone
        self.target_index = target_index
        self.is_entry = is_entry
        self.is_capture = is_capture
        self.captured_tokens = captured_tokens or []
        self.reaches_home = reaches_home
        self.enters_inner = enters_inner

    def describe(self) -> str:
        """Human-readable description for move selection menus."""
        t_name = f"Token #{self.token.token_num}"
        if self.is_entry:
            dest = f"({self.to_coord[0]}, {self.to_coord[1]}) [Safe Base]"
            return f"{t_name}: Enter onto board at {dest}"

        src = f"({self.from_coord[0]}, {self.from_coord[1]})"
        dest = f"({self.to_coord[0]}, {self.to_coord[1]})"

        tags = []
        if self.reaches_home:
            tags.append(Style.colorize("★ REACHES HOME ★", Style.YELLOW, Style.BOLD))
        elif self.is_capture:
            cap_names = ", ".join([f"P{ct.player_id}-{ct.token_num}" for ct in self.captured_tokens])
            tags.append(Style.colorize(f"⚔ CAPTURE {cap_names}!", Style.RED, Style.BOLD))
        elif self.enters_inner:
            tags.append(Style.colorize("↗ Enters Inner Ring", Style.CYAN))

        tag_str = f" [{', '.join(tags)}]" if tags else ""
        return f"{t_name}: Move {src} -> {dest}{tag_str}"


# ============================================================================
# Board & Path Logic
# ============================================================================
class Board:
    """
    Encapsulates the 5x5 Chowka Bara board geometry, tracks, and safe squares.
    """

    SAFE_SQUARES = {
        (0, 2),  # North Safe Square (Player 2 Base)
        (4, 2),  # South Safe Square (Player 1 Base)
        (2, 0),  # West Safe Square
        (2, 4),  # East Safe Square
        (2, 2),  # Center Square (Home / Goal)
    }

    HOME_COORD = (2, 2)

    # Player 1 (South): Moves anti-clockwise along outer loop, then clockwise along inner loop
    P1_OUTER_PATH = [
        (4, 2), (4, 3), (4, 4), (3, 4),
        (2, 4), (1, 4), (0, 4), (0, 3),
        (0, 2), (0, 1), (0, 0), (1, 0),
        (2, 0), (3, 0), (4, 0), (4, 1),
    ]
    P1_INNER_PATH = [
        (3, 1), (2, 1), (1, 1), (1, 2),
        (1, 3), (2, 3), (3, 3), (3, 2),
    ]

    # Player 2 (North): Moves anti-clockwise along outer loop, then clockwise along inner loop
    P2_OUTER_PATH = [
        (0, 2), (0, 1), (0, 0), (1, 0),
        (2, 0), (3, 0), (4, 0), (4, 1),
        (4, 2), (4, 3), (4, 4), (3, 4),
        (2, 4), (1, 4), (0, 4), (0, 3),
    ]
    P2_INNER_PATH = [
        (1, 3), (2, 3), (3, 3), (3, 2),
        (3, 1), (2, 1), (1, 1), (1, 2),
    ]

    @classmethod
    def is_safe(cls, coord: Tuple[int, int]) -> bool:
        return coord in cls.SAFE_SQUARES

    @classmethod
    def get_paths(cls, player_id: int) -> Tuple[List[Tuple[int, int]], List[Tuple[int, int]]]:
        if player_id == 1:
            return cls.P1_OUTER_PATH, cls.P1_INNER_PATH
        return cls.P2_OUTER_PATH, cls.P2_INNER_PATH

    @classmethod
    def render(cls, player1: Player, player2: Player) -> str:
        """
        Produce a crisp 5x5 ASCII/ANSI grid with cell coordinates,
        safe markers, and colored token indicators.
        """
        cell_width = 13
        # Map coordinates to tokens
        p1_map: Dict[Tuple[int, int], List[int]] = {}
        p2_map: Dict[Tuple[int, int], List[int]] = {}

        for t in player1.tokens:
            if t.state in (TokenState.ACTIVE, TokenState.HOME) and t.coord:
                p1_map.setdefault(t.coord, []).append(t.token_num)

        for t in player2.tokens:
            if t.state in (TokenState.ACTIVE, TokenState.HOME) and t.coord:
                p2_map.setdefault(t.coord, []).append(t.token_num)

        # Unicode box borders
        t_border = "┌" + "┬".join(["─" * cell_width for _ in range(5)]) + "┐"
        m_border = "├" + "┼".join(["─" * cell_width for _ in range(5)]) + "┤"
        b_border = "└" + "┴".join(["─" * cell_width for _ in range(5)]) + "┘"

        output_lines = [t_border]

        for r in range(5):
            line_top = ""
            line_mid = ""
            line_bot = ""

            for c in range(5):
                coord = (r, c)
                is_safe = cls.is_safe(coord)
                is_home = (coord == cls.HOME_COORD)

                # Line 1: Header / Coordinate / Safe Tag
                if is_home:
                    l1 = Style.colorize("★ HOME ★", Style.YELLOW, Style.BOLD)
                elif is_safe:
                    l1 = Style.colorize(f"({r},{c}) [SAFE]", Style.GREEN, Style.BOLD)
                else:
                    l1 = Style.colorize(f"({r},{c})", Style.DIM)

                # Line 2: Tokens present in this square
                p1_toks = p1_map.get(coord, [])
                p2_toks = p2_map.get(coord, [])

                token_parts = []
                if p1_toks:
                    nums = ",".join(map(str, sorted(p1_toks)))
                    token_parts.append(Style.colorize(f"P1:{nums}", player1.color_style, Style.BOLD))
                if p2_toks:
                    nums = ",".join(map(str, sorted(p2_toks)))
                    token_parts.append(Style.colorize(f"P2:{nums}", player2.color_style, Style.BOLD))
                l2 = " ".join(token_parts)

                # Line 3: Special landmark indicator
                if coord == (4, 2):
                    l3 = Style.colorize("P1 Start (S)", player1.color_style)
                elif coord == (0, 2):
                    l3 = Style.colorize("P2 Start (N)", player2.color_style)
                elif coord in ((2, 0), (2, 4)):
                    l3 = Style.colorize("Shelter Zone", Style.GREEN)
                elif is_home:
                    l3 = Style.colorize("Victory Center", Style.YELLOW)
                else:
                    l3 = ""

                line_top += "│" + Style.center_colored(l1, cell_width)
                line_mid += "│" + Style.center_colored(l2, cell_width)
                line_bot += "│" + Style.center_colored(l3, cell_width)

            output_lines.append(line_top + "│")
            output_lines.append(line_mid + "│")
            output_lines.append(line_bot + "│")

            if r < 4:
                output_lines.append(m_border)

        output_lines.append(b_border)
        return "\n".join(output_lines)


# ============================================================================
# Main Game Engine
# ============================================================================
class ChowkaBaraGame:
    """Coordinates game rules, turn loops, cowrie tosses, inputs, and states."""

    def __init__(self):
        Style.init()
        self.board = Board()
        self.players = [
            Player(1, "Player 1", (4, 2), Style.CYAN),
            Player(2, "Player 2", (0, 2), Style.MAGENTA),
        ]
        self.current_player_idx = 0
        self.game_over = False
        self.winner: Optional[Player] = None
        self.turn_number = 1

    @property
    def current_player(self) -> Player:
        return self.players[self.current_player_idx]

    @property
    def opponent_player(self) -> Player:
        return self.players[1 - self.current_player_idx]

    def reset_game(self) -> None:
        """Reset all game variables to start fresh."""
        for p in self.players:
            p.reset()
        self.current_player_idx = 0
        self.game_over = False
        self.winner = None
        self.turn_number = 1

    def clear_screen(self) -> None:
        """Clear terminal screen cleanly across platforms."""
        os.system("cls" if os.name == "nt" else "clear")

    def display_header(self) -> None:
        """Display an eye-catching ASCII title banner."""
        banner = r"""
   ██████╗██╗  ██╗ ██████╗ ██╗    ██╗██╗  ██╗ █████╗     ██████╗  █████╗ ██████╗  █████╗ 
  ██╔════╝██║  ██║██╔═══██╗██║    ██║██║ ██╔╝██╔══██╗    ██╔══██╗██╔══██╗██╔══██╗██╔══██╗
  ██║     ███████║██║   ██║██║ █╗ ██║█████╔╝ ███████║    ██████╔╝███████║██████╔╝███████║
  ██║     ██╔══██║██║   ██║██║███╗██║██╔═██╗ ██╔══██║    ██╔══██╗██╔══██║██╔══██╗██╔══██║
  ╚██████╗██║  ██║╚██████╔╝╚███╔███╔╝██║  ██╗██║  ██║    ██████╔╝██║  ██║██║  ██║██║  ██║
   ╚═════╝╚═╝  ╚═╝ ╚═════╝  ╚══╝╚══╝ ╚═╝  ╚═╝╚═╝  ╚═╝    ╚═════╝ ╚═╝  ╚═╝╚═╝  ╚═╝╚═╝  ╚═╝
        Traditional 5x5 Indian Board Game • 2-Player Tactical Cowrie Race
        """
        print(Style.colorize(banner, Style.YELLOW, Style.BOLD))

    def display_rules(self) -> None:
        """Print full, structured rules and gameplay instructions."""
        rules_text = f"""
{Style.colorize("============================= GAME INSTRUCTIONS =============================", Style.YELLOW, Style.BOLD)}

{Style.colorize("1. THE OBJECTIVE", Style.CYAN, Style.BOLD)}
   Navigate all 4 of your tokens around the board, spiral into the inner track,
   and be the first player to land ALL 4 tokens precisely into the central HOME square (2, 2).

{Style.colorize("2. COWRIE SHELL DICE (Kavade)", Style.CYAN, Style.BOLD)}
   Movement is determined by throwing 4 cowrie shells:
     • 1 Mouth Up, 3 Closed   = {Style.colorize("1 step", Style.BOLD)}  (Eka)
     • 2 Mouths Up, 2 Closed  = {Style.colorize("2 steps", Style.BOLD)} (Dwo)
     • 3 Mouths Up, 1 Closed  = {Style.colorize("3 steps", Style.BOLD)} (Theen)
     • 4 Mouths Up, 0 Closed  = {Style.colorize("4 steps", Style.BOLD)} (Chowka) {Style.colorize("+ BONUS TURN!", Style.GREEN, Style.BOLD)}
     • 0 Mouths Up, 4 Closed  = {Style.colorize("8 steps", Style.BOLD)} (Baara / Ashta) {Style.colorize("+ BONUS TURN!", Style.GREEN, Style.BOLD)}

{Style.colorize("3. ENTERING TOKENS ONTO THE BOARD", Style.CYAN, Style.BOLD)}
   • Tokens begin off-board in your Home Yard.
   • A roll of {Style.colorize("1, 4, or 8", Style.BOLD)} allows you to enter a token onto your designated
     starting safe square:
       - Player 1 (South): Starts at {Style.colorize("(4, 2)", Style.CYAN, Style.BOLD)}
       - Player 2 (North): Starts at {Style.colorize("(0, 2)", Style.MAGENTA, Style.BOLD)}

{Style.colorize("4. PATHWAYS & THE INNER RING GATEKEEPER RULE", Style.CYAN, Style.BOLD)}
   • {Style.colorize("Outer Track:", Style.BOLD)} Tokens travel {Style.colorize("Anti-Clockwise", Style.BOLD)} along the 16 outer squares.
   • {Style.colorize("Inner Track Gatekeeper:", Style.BOLD)} In authentic Chowka Bara, your tokens {Style.colorize("CANNOT", Style.RED, Style.BOLD)}
     enter the inner ring until you have successfully {Style.colorize("CAPTURED (CUT)", Style.RED, Style.BOLD)} at least one opponent token!
     If you haven't made a capture yet, your token loops around the outer perimeter again.
   • Once unlocked, tokens turn inward and travel {Style.colorize("Clockwise", Style.BOLD)} through the 8 inner squares.

{Style.colorize("5. SAFE SQUARES (Ghattas)", Style.CYAN, Style.BOLD)}
   • 5 squares are marked {Style.colorize("[SAFE]", Style.GREEN, Style.BOLD)}: (4, 2), (0, 2), (2, 0), (2, 4), and center (2, 2).
   • Tokens resting on safe squares {Style.colorize("CANNOT BE CAPTURED", Style.GREEN, Style.BOLD)}. Opposing tokens can share these squares.

{Style.colorize("6. CAPTURING OPPONENT TOKENS (Cutting)", Style.CYAN, Style.BOLD)}
   • Landing on an opponent's token on an {Style.colorize("UNSAFE square", Style.RED, Style.BOLD)} captures it!
   • The captured token is sent all the way back to the opponent's Yard.
   • Capturing rewards you with an {Style.colorize("EXTRA TURN", Style.GREEN, Style.BOLD)} and unlocks inner ring entry!

{Style.colorize("7. REACHING HOME & WINNING", Style.CYAN, Style.BOLD)}
   • To enter the central HOME square (2, 2), you must land by an {Style.colorize("EXACT ROLL", Style.BOLD)}.
   • The first player whose all 4 tokens reach Home wins the game!
=============================================================================
"""
        print(rules_text)

    def display_player_dashboard(self) -> None:
        """Display token positions, capture status, and game metrics."""
        divider = Style.colorize("─" * 71, Style.GRAY)
        print(divider)

        for p in self.players:
            # Eligibility label
            if p.has_captured:
                status = Style.colorize("UNLOCKED (Captured Opponent)", Style.GREEN, Style.BOLD)
            else:
                status = Style.colorize("LOCKED (Capture Required)", Style.RED, Style.BOLD)

            hdr = f"{p.colored_name()} | Start: {p.start_coord} | Inner Track: {status}"
            print(hdr)

            # Tokens summary
            tok_strs = []
            for t in p.tokens:
                if t.state == TokenState.YARD:
                    pos = Style.colorize("Yard [Waiting to Enter]", Style.GRAY)
                elif t.state == TokenState.HOME:
                    pos = Style.colorize("★ HOME (Goal reached) ★", Style.YELLOW, Style.BOLD)
                else:
                    zone_label = "Outer Ring" if t.track_zone == "OUTER" else "Inner Ring"
                    pos = f"{t.coord} [{zone_label}]"
                tok_strs.append(f"  • Token #{t.token_num}: {pos}")

            for i in range(0, 4, 2):
                col1 = Style.ljust_colored(tok_strs[i], 35)
                col2 = tok_strs[i + 1] if i + 1 < 4 else ""
                print(f"{col1} {col2}")
            print(divider)

    def calculate_valid_moves(self, player: Player, roll: int) -> List[Move]:
        """
        Evaluate and return all legal moves available for the rolled dice value.
        """
        valid_moves: List[Move] = []
        outer_path, inner_path = Board.get_paths(player.id)
        opponent = self.players[1 - (player.id - 1)]

        # Group tokens in Yard: only need to evaluate entry once since all Yard tokens are equivalent
        yard_tokens = player.tokens_in_yard
        if yard_tokens and roll in (1, 4, 8):
            # Pick first available yard token
            first_yard = yard_tokens[0]
            start_coord = player.start_coord
            # Start coordinate is inherently safe, so entry cannot capture
            valid_moves.append(
                Move(
                    token=first_yard,
                    from_coord=None,
                    to_coord=start_coord,
                    target_zone="OUTER",
                    target_index=0,
                    is_entry=True,
                    is_capture=False,
                    reaches_home=False,
                    enters_inner=False,
                )
            )

        # Evaluate active tokens on board
        for token in player.tokens_active:
            res = self._simulate_step(token, roll, player.has_captured, outer_path, inner_path)
            if res is None:
                continue  # Move invalid (e.g. overshot Home)

            dest_zone, dest_index, dest_coord, reached_home, entered_inner = res

            # Check capture conditions
            is_capture = False
            captured_tokens: List[Token] = []

            if not Board.is_safe(dest_coord):
                # Check if opponent has tokens on this unsafe square
                opp_here = [ot for ot in opponent.tokens_active if ot.coord == dest_coord]
                if opp_here:
                    is_capture = True
                    captured_tokens = opp_here

            valid_moves.append(
                Move(
                    token=token,
                    from_coord=token.coord,
                    to_coord=dest_coord,
                    target_zone=dest_zone,
                    target_index=dest_index,
                    is_entry=False,
                    is_capture=is_capture,
                    captured_tokens=captured_tokens,
                    reaches_home=reached_home,
                    enters_inner=entered_inner,
                )
            )

        return valid_moves

    def _simulate_step(
        self,
        token: Token,
        roll: int,
        has_captured: bool,
        outer_path: List[Tuple[int, int]],
        inner_path: List[Tuple[int, int]],
    ) -> Optional[Tuple[str, int, Tuple[int, int], bool, bool]]:
        """
        Step-by-step path simulator verifying wrap-around, inner transition,
        and exact count home arrival.
        """
        curr_zone = token.track_zone
        curr_idx = token.track_index
        entered_inner = False

        for step in range(roll):
            if curr_zone == "OUTER":
                if curr_idx == 15:
                    if has_captured:
                        curr_zone = "INNER"
                        curr_idx = 0
                        entered_inner = True
                    else:
                        # Continue outer perimeter lap
                        curr_idx = 0
                else:
                    curr_idx += 1
            elif curr_zone == "INNER":
                if curr_idx == 7:
                    # Next step is HOME
                    curr_zone = "HOME"
                    curr_idx = 0
                else:
                    curr_idx += 1
            elif curr_zone == "HOME":
                # Overshot Home! Not an exact roll
                return None

        # Determine target coordinates
        if curr_zone == "OUTER":
            dest_coord = outer_path[curr_idx]
            reaches_home = False
        elif curr_zone == "INNER":
            dest_coord = inner_path[curr_idx]
            reaches_home = False
        elif curr_zone == "HOME":
            dest_coord = Board.HOME_COORD
            reaches_home = True
        else:
            return None

        return curr_zone, curr_idx, dest_coord, reaches_home, entered_inner

    def execute_move(self, move: Move) -> Tuple[bool, str]:
        """
        Apply a selected move, handle captures, safe spots, and determine bonus turns.
        Returns: (grants_extra_turn: bool, event_summary: str)
        """
        player = self.current_player
        token = move.token
        events = []
        grants_extra_turn = False

        if move.is_entry:
            token.enter_board(move.to_coord)
            events.append(f"{player.colored_name()} entered {player.colored_token_tag(token.token_num)} onto the board.")
        elif move.reaches_home:
            token.reach_home(move.to_coord)
            events.append(
                f"{Style.colorize('★ VICTORY STEP! ', Style.YELLOW, Style.BOLD)}"
                f"{player.colored_token_tag(token.token_num)} reached HOME!"
            )
            # Traditional variants often award a bonus turn when a token reaches Home
            grants_extra_turn = True
        else:
            token.move_to(move.target_zone, move.target_index, move.to_coord)
            events.append(f"{player.colored_token_tag(token.token_num)} moved to {move.to_coord}.")

        # Handle captures
        if move.is_capture and move.captured_tokens:
            for ct in move.captured_tokens:
                ct.reset()
                player.total_captures += 1
                events.append(
                    Style.colorize(
                        f"⚔ CUT! {player.colored_name()} captured opponent's Token [P{ct.player_id}-{ct.token_num}]! "
                        f"Sent back to Yard!",
                        Style.RED,
                        Style.BOLD,
                    )
                )

            if not player.has_captured:
                player.has_captured = True
                events.append(
                    Style.colorize(
                        f"🔓 INNER RING UNLOCKED for {player.colored_name()}! All tokens may now turn toward Home!",
                        Style.GREEN,
                        Style.BOLD,
                    )
                )

            # Capturing an opponent ALWAYS grants an extra turn
            grants_extra_turn = True

        return grants_extra_turn, "\n".join(events)

    def prompt_user_choice(self, prompt: str, valid_options: List[str]) -> str:
        """Robust input prompt that accepts only valid options without crashing."""
        while True:
            try:
                user_input = input(prompt).strip().lower()
            except (EOFError, KeyboardInterrupt):
                print("\n\nGame interrupted. Exiting gracefully. Goodbye!")
                sys.exit(0)

            if user_input in valid_options:
                return user_input

            print(
                Style.colorize(
                    f"Invalid input '{user_input}'. Please choose from: {', '.join(valid_options)}",
                    Style.RED,
                )
            )

    def play_turn(self) -> None:
        """Handle a single player's turn, including rolls, moves, and bonus turns."""
        player = self.current_player
        turn_active = True

        while turn_active and not self.game_over:
            self.clear_screen()
            self.display_header()
            print(Board.render(self.players[0], self.players[1]))
            print()
            self.display_player_dashboard()

            print(
                f"\n=== {Style.colorize(f'TURN {self.turn_number}: {player.name.upper()}', player.color_style, Style.BOLD)} ==="
            )

            # Roll prompt with command options
            cmd_prompt = (
                f"{player.colored_name()}, press {Style.colorize('[Enter]', Style.BOLD)} to toss cowrie shells "
                f"(or '{Style.colorize('q', Style.YELLOW)}' to quit, '{Style.colorize('r', Style.YELLOW)}' to restart, '{Style.colorize('h', Style.YELLOW)}' for rules): "
            )
            try:
                cmd = input(cmd_prompt).strip().lower()
            except (EOFError, KeyboardInterrupt):
                print("\n\nGame interrupted. Exiting. Goodbye!")
                sys.exit(0)

            if cmd in ("q", "quit", "exit"):
                confirm = self.prompt_user_choice("Are you sure you want to quit? (y/n): ", ["y", "n"])
                if confirm == "y":
                    print("Thank you for playing Chowka Bara! Goodbye.")
                    sys.exit(0)
                continue
            elif cmd in ("r", "restart"):
                confirm = self.prompt_user_choice("Are you sure you want to restart the game? (y/n): ", ["y", "n"])
                if confirm == "y":
                    self.reset_game()
                    return
                continue
            elif cmd in ("h", "help", "rules"):
                self.clear_screen()
                self.display_rules()
                input(f"Press {Style.colorize('[Enter]', Style.BOLD)} to return to the board...")
                continue

            # Roll the cowrie shells
            player.total_rolls += 1
            roll_val, shells, desc, is_bonus_roll = CowrieShells.roll()

            print("\nTossing cowrie shells...\n")
            print(CowrieShells.render_shells(shells))
            print()
            roll_banner = f"  >>> RESULT: {Style.colorize(desc, Style.YELLOW, Style.BOLD)} <<<"
            print(roll_banner)

            # Calculate moves
            valid_moves = self.calculate_valid_moves(player, roll_val)

            if not valid_moves:
                print(
                    Style.colorize(
                        f"\nNo valid moves possible with a roll of {roll_val}.",
                        Style.GRAY,
                    )
                )

                if is_bonus_roll:
                    print(
                        Style.colorize(
                            f"★ BONUS ROLL: Rolled a {roll_val}! You get an extra roll despite no available moves!",
                            Style.GREEN,
                            Style.BOLD,
                        )
                    )
                    input(f"\nPress {Style.colorize('[Enter]', Style.BOLD)} to take your bonus turn...")
                    continue
                else:
                    input(f"\nPress {Style.colorize('[Enter]', Style.BOLD)} to pass turn to opponent...")
                    turn_active = False
                    break

            # Display available moves
            print(f"\n{Style.colorize('Available Valid Moves:', Style.BOLD)}")
            for idx, move in enumerate(valid_moves, start=1):
                print(f"  [{Style.colorize(str(idx), Style.BOLD)}] {move.describe()}")

            # Prompt selection
            valid_indices = [str(i) for i in range(1, len(valid_moves) + 1)]
            choice_str = self.prompt_user_choice(
                f"\nSelect token move ({valid_indices[0]}-{valid_indices[-1]}): ",
                valid_indices,
            )
            chosen_move = valid_moves[int(choice_str) - 1]

            # Execute move
            bonus_from_action, event_msg = self.execute_move(chosen_move)

            # Show outcome
            print(f"\n{event_msg}")

            # Check win condition
            if player.has_won():
                self.game_over = True
                self.winner = player
                return

            # Determine extra turn
            earned_extra = is_bonus_roll or bonus_from_action
            if earned_extra:
                reasons = []
                if is_bonus_roll:
                    reasons.append(f"rolling {roll_val}")
                if chosen_move.is_capture:
                    reasons.append("capturing an opponent token")
                if chosen_move.reaches_home:
                    reasons.append("reaching Home")

                reason_str = " and ".join(reasons)
                print(
                    Style.colorize(
                        f"\n★ EXTRA TURN GRANTED to {player.name} for {reason_str}! Roll again!",
                        Style.GREEN,
                        Style.BOLD,
                    )
                )
                input(f"Press {Style.colorize('[Enter]', Style.BOLD)} to continue your turn...")
                # Loop continues for current player
            else:
                input(f"\nMove completed. Press {Style.colorize('[Enter]', Style.BOLD)} to end turn...")
                turn_active = False

        # Switch player
        self.current_player_idx = 1 - self.current_player_idx
        self.turn_number += 1

    def run(self) -> None:
        """Main game loop and lifecycle controller."""
        while True:
            self.clear_screen()
            self.display_header()
            print(f"{Style.colorize('MAIN MENU', Style.BOLD)}")
            print("  [1] Start 2-Player Game")
            print("  [2] View Traditional Rules & How to Play")
            print("  [3] Exit Game")

            menu_choice = self.prompt_user_choice("\nEnter your choice (1-3): ", ["1", "2", "3"])

            if menu_choice == "2":
                self.clear_screen()
                self.display_rules()
                input(f"\nPress {Style.colorize('[Enter]', Style.BOLD)} to return to Main Menu...")
                continue
            elif menu_choice == "3":
                print("Thank you for playing Chowka Bara. Have a great day!")
                return

            # Start Game: Optionally customize names
            self.reset_game()
            self.clear_screen()
            self.display_header()
            print(f"{Style.colorize('PLAYER SETUP', Style.BOLD)}")
            p1_name = input("Enter Name for Player 1 (South / Default: 'Player 1'): ").strip()
            p2_name = input("Enter Name for Player 2 (North / Default: 'Player 2'): ").strip()

            if p1_name:
                self.players[0].name = p1_name
            if p2_name:
                self.players[1].name = p2_name

            print(f"\nWelcome {self.players[0].colored_name()} and {self.players[1].colored_name()}!")
            input(f"Press {Style.colorize('[Enter]', Style.BOLD)} to begin the match...")

            # Match Loop
            while not self.game_over:
                self.play_turn()

            # Winner Announcement
            self.clear_screen()
            self.display_header()
            print(Board.render(self.players[0], self.players[1]))
            print()
            self.display_player_dashboard()

            if self.winner:
                win_box = f"""
  ╔═════════════════════════════════════════════════════════════════════════╗
  ║                                                                         ║
  ║     🎉🎉🎉   CONGRATULATIONS! {self.winner.name.upper()} WINS!   🎉🎉🎉     ║
  ║                                                                         ║
  ║   All 4 tokens have successfully reached the sacred center of Home!   ║
  ║                                                                         ║
  ║   Match Stats:                                                          ║
  ║     • Total Turns Played: {self.turn_number:<44}║
  ║     • Winner Total Shell Rolls: {self.winner.total_rolls:<38}║
  ║     • Winner Captures Made: {self.winner.total_captures:<42}║
  ╚═════════════════════════════════════════════════════════════════════════╝
                """
                print(Style.colorize(win_box, Style.YELLOW, Style.BOLD))

            again = self.prompt_user_choice("\nWould you like to play another game? (y/n): ", ["y", "n"])
            if again != "y":
                print("\nThank you for playing traditional Chowka Bara! Goodbye.\n")
                break


# ============================================================================
# Entry Point
# ============================================================================
def main():
    try:
        game = ChowkaBaraGame()
        game.run()
    except (KeyboardInterrupt, EOFError):
        print("\n\nGame exited. Goodbye!")
        sys.exit(0)


if __name__ == "__main__":
    main()


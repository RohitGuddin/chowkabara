/**
 * Chowka Bara (5x5 Traditional Indian Board Game)
 * Complete Web UI & Rules Engine
 */

const SAFE_SQUARES = new Set(["0,2", "4,2", "2,0", "2,4", "2,2"]);
const HOME_COORD = [2, 2];

const P1_OUTER_PATH = [
  [4, 2], [4, 3], [4, 4], [3, 4],
  [2, 4], [1, 4], [0, 4], [0, 3],
  [0, 2], [0, 1], [0, 0], [1, 0],
  [2, 0], [3, 0], [4, 0], [4, 1],
];
const P1_INNER_PATH = [
  [3, 1], [2, 1], [1, 1], [1, 2],
  [1, 3], [2, 3], [3, 3], [3, 2],
];

const P2_OUTER_PATH = [
  [0, 2], [0, 1], [0, 0], [1, 0],
  [2, 0], [3, 0], [4, 0], [4, 1],
  [4, 2], [4, 3], [4, 4], [3, 4],
  [2, 4], [1, 4], [0, 4], [0, 3],
];
const P2_INNER_PATH = [
  [1, 3], [2, 3], [3, 3], [3, 2],
  [3, 1], [2, 1], [1, 1], [1, 2],
];

const SHELL_NAMES = {
  1: { name: "Eka (1)", sub: "Move 1 step" },
  2: { name: "Dwo (2)", sub: "Move 2 steps" },
  3: { name: "Theen (3)", sub: "Move 3 steps" },
  4: { name: "Chowka (4)", sub: "Move 4 steps • BONUS TURN!" },
  8: { name: "Baara / Ashta (8)", sub: "Move 8 steps • BONUS TURN!" },
};

function coordKey(coord) {
  return `${coord[0]},${coord[1]}`;
}

function isSafe(coord) {
  return SAFE_SQUARES.has(coordKey(coord));
}

function getPaths(playerId) {
  return playerId === 1
    ? { outer: P1_OUTER_PATH, inner: P1_INNER_PATH }
    : { outer: P2_OUTER_PATH, inner: P2_INNER_PATH };
}

/* Lightweight Web Audio Synthesizer for tactile shell & token sounds */
class SoundFX {
  constructor() {
    this.enabled = true;
    this.ctx = null;
  }

  ensureCtx() {
    if (!this.enabled) return null;
    if (!this.ctx && (window.AudioContext || window.webkitAudioContext)) {
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      this.ctx = new AudioCtx();
    }
    if (this.ctx && this.ctx.state === "suspended") {
      this.ctx.resume().catch(() => {});
    }
    return this.ctx;
  }

  playTone(freq, duration, type = "sine", gainVal = 0.08, delay = 0) {
    const ctx = this.ensureCtx();
    if (!ctx) return;
    const now = ctx.currentTime + delay;
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = type;
    osc.frequency.setValueAtTime(freq, now);
    gain.gain.setValueAtTime(gainVal, now);
    gain.gain.exponentialRampToValueAtTime(0.001, now + duration);
    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.start(now);
    osc.stop(now + duration);
  }

  shells() {
    this.playTone(520, 0.05, "triangle", 0.07, 0);
    this.playTone(680, 0.05, "triangle", 0.06, 0.06);
    this.playTone(440, 0.06, "triangle", 0.07, 0.12);
    this.playTone(740, 0.07, "triangle", 0.06, 0.18);
  }

  move() {
    this.playTone(420, 0.09, "sine", 0.08, 0);
  }

  capture() {
    this.playTone(300, 0.12, "sawtooth", 0.08, 0);
    this.playTone(210, 0.2, "sawtooth", 0.08, 0.1);
  }

  home() {
    this.playTone(523.25, 0.12, "triangle", 0.09, 0);
    this.playTone(659.25, 0.12, "triangle", 0.09, 0.1);
    this.playTone(783.99, 0.25, "triangle", 0.1, 0.2);
  }

  win() {
    [523.25, 659.25, 783.99, 1046.5].forEach((f, idx) => {
      this.playTone(f, 0.28, "triangle", 0.1, idx * 0.11);
    });
  }
}

class ChowkaBaraWeb {
  constructor() {
    this.sfx = new SoundFX();
    this.players = [this.createPlayer(1, "Player 1", [4, 2]), this.createPlayer(2, "Player 2", [0, 2])];
    this.currentPlayerIdx = 0;
    this.turnNumber = 1;
    this.phase = "ROLL"; // "ROLL" | "MOVE" | "OVER"
    this.currentRoll = null;
    this.isBonusRoll = false;
    this.validMoves = [];

    this.cacheDom();
    this.bindEvents();
    this.buildBoardGrid();
    this.renderAll();
  }

  createPlayer(id, name, startCoord) {
    return {
      id,
      name,
      startCoord,
      hasCaptured: false,
      totalRolls: 0,
      totalCuts: 0,
      tokens: [1, 2, 3, 4].map((num) => ({
        playerId: id,
        num,
        state: "YARD", // "YARD" | "ACTIVE" | "HOME"
        zone: "YARD",  // "YARD" | "OUTER" | "INNER" | "HOME"
        index: -1,
        coord: null,
      })),
    };
  }

  cacheDom() {
    this.boardGrid = document.getElementById("board-grid");
    this.turnBanner = document.getElementById("turn-banner");
    this.turnBannerText = document.getElementById("turn-banner-text");

    this.btnRoll = document.getElementById("btn-roll");
    this.shellsTray = document.getElementById("shells-tray");
    this.rollNumber = document.getElementById("roll-number");
    this.rollName = document.getElementById("roll-name");
    this.rollSub = document.getElementById("roll-sub");
    this.movesList = document.getElementById("moves-list");
    this.matchLog = document.getElementById("match-log");

    this.setupModal = document.getElementById("setup-modal");
    this.setupForm = document.getElementById("setup-form");
    this.rulesModal = document.getElementById("rules-modal");
    this.winModal = document.getElementById("win-modal");
  }

  bindEvents() {
    this.setupForm.addEventListener("submit", (e) => {
      e.preventDefault();
      const p1 = document.getElementById("input-p1-name").value.trim() || "Player 1";
      const p2 = document.getElementById("input-p2-name").value.trim() || "Player 2";
      this.startNewMatch(p1, p2);
      this.setupModal.classList.add("hidden");
    });

    this.btnRoll.addEventListener("click", () => this.handleRoll());

    document.addEventListener("keydown", (e) => {
      if (e.code === "Space" && this.phase === "ROLL" && this.setupModal.classList.contains("hidden") && this.rulesModal.classList.contains("hidden") && this.winModal.classList.contains("hidden")) {
        e.preventDefault();
        this.handleRoll();
      }
    });

    document.getElementById("btn-restart").addEventListener("click", () => {
      this.setupModal.classList.remove("hidden");
    });

    document.getElementById("btn-play-again").addEventListener("click", () => {
      this.winModal.classList.add("hidden");
      this.setupModal.classList.remove("hidden");
    });

    document.getElementById("btn-rules").addEventListener("click", () => {
      this.rulesModal.classList.remove("hidden");
    });
    document.getElementById("btn-close-rules").addEventListener("click", () => {
      this.rulesModal.classList.add("hidden");
    });
    document.getElementById("btn-ok-rules").addEventListener("click", () => {
      this.rulesModal.classList.add("hidden");
    });

    const btnSound = document.getElementById("btn-sound");
    btnSound.addEventListener("click", () => {
      this.sfx.enabled = !this.sfx.enabled;
      btnSound.setAttribute("aria-pressed", String(this.sfx.enabled));
      document.getElementById("sound-icon").textContent = this.sfx.enabled ? "🔊" : "🔇";
    });
  }

  startNewMatch(p1Name, p2Name) {
    this.players = [
      this.createPlayer(1, p1Name, [4, 2]),
      this.createPlayer(2, p2Name, [0, 2]),
    ];
    this.currentPlayerIdx = 0;
    this.turnNumber = 1;
    this.phase = "ROLL";
    this.currentRoll = null;
    this.isBonusRoll = false;
    this.validMoves = [];

    this.matchLog.innerHTML = "";
    this.addLog(`Match started: ${p1Name} (South) vs ${p2Name} (North).`, "info");
    this.rollNumber.textContent = "—";
    this.rollName.textContent = "Ready to Toss";
    this.rollSub.textContent = "Press Toss Cowrie Shells or Spacebar";
    this.renderAll();
  }

  buildBoardGrid() {
    this.boardGrid.innerHTML = "";
    this.cellEls = {};

    for (let r = 0; r < 5; r++) {
      for (let c = 0; c < 5; c++) {
        const key = `${r},${c}`;
        const cell = document.createElement("div");
        cell.className = "board-cell";
        cell.dataset.coord = key;

        if (r === 2 && c === 2) {
          cell.classList.add("home-cell");
        } else if (SAFE_SQUARES.has(key)) {
          cell.classList.add("safe-cell");
        }
        if (r === 4 && c === 2) cell.classList.add("p1-start-cell");
        if (r === 0 && c === 2) cell.classList.add("p2-start-cell");

        const coordSpan = document.createElement("span");
        coordSpan.className = "cell-coord";
        coordSpan.textContent = `(${r},${c})`;
        cell.appendChild(coordSpan);

        if (r === 2 && c === 2) {
          const wm = document.createElement("span");
          wm.className = "cell-watermark";
          wm.textContent = "★";
          cell.appendChild(wm);

          const tag = document.createElement("span");
          tag.className = "cell-base-tag";
          tag.textContent = "HOME";
          cell.appendChild(tag);
        } else if (SAFE_SQUARES.has(key)) {
          const wm = document.createElement("span");
          wm.className = "cell-watermark";
          wm.textContent = "✕";
          cell.appendChild(wm);

          if (r === 4 && c === 2) {
            const tag = document.createElement("span");
            tag.className = "cell-base-tag";
            tag.textContent = "P1 Start";
            cell.appendChild(tag);
          } else if (r === 0 && c === 2) {
            const tag = document.createElement("span");
            tag.className = "cell-base-tag";
            tag.textContent = "P2 Start";
            cell.appendChild(tag);
          }
        }

        const tokensWrap = document.createElement("div");
        tokensWrap.className = "cell-tokens";
        cell.appendChild(tokensWrap);

        this.boardGrid.appendChild(cell);
        this.cellEls[key] = { cell, tokensWrap };
      }
    }
  }

  get currentPlayer() {
    return this.players[this.currentPlayerIdx];
  }

  get opponentPlayer() {
    return this.players[1 - this.currentPlayerIdx];
  }

  handleRoll() {
    if (this.phase !== "ROLL") return;

    this.sfx.shells();
    const player = this.currentPlayer;
    player.totalRolls += 1;

    // Roll 4 cowrie shells
    const shells = Array.from({ length: 4 }, () => (Math.random() < 0.5 ? 1 : 0));
    const mouthsUp = shells.reduce((a, b) => a + b, 0);
    const rollVal = mouthsUp === 0 ? 8 : mouthsUp;
    const isBonus = rollVal === 4 || rollVal === 8;

    this.currentRoll = rollVal;
    this.isBonusRoll = isBonus;

    // Animate shells
    const shellEls = this.shellsTray.querySelectorAll(".cowrie-shell");
    shellEls.forEach((el, idx) => {
      el.classList.remove("rolling", "open", "closed");
      void el.offsetWidth; // trigger reflow
      el.classList.add("rolling", shells[idx] === 1 ? "open" : "closed");
    });

    const info = SHELL_NAMES[rollVal];
    this.rollNumber.textContent = String(rollVal);
    this.rollName.textContent = info.name;
    this.rollSub.textContent = info.sub;

    this.validMoves = this.calculateValidMoves(player, rollVal);

    if (this.validMoves.length === 0) {
      this.addLog(`${player.name} rolled ${rollVal} (${info.name}) — no valid moves.`, "info");
      if (isBonus) {
        this.addLog(`Bonus Roll! ${player.name} gets to toss again.`, "bonus");
        this.phase = "ROLL";
        this.renderAll();
      } else {
        this.phase = "WAIT";
        this.renderAll();
        setTimeout(() => {
          this.advanceTurn();
        }, 900);
      }
      return;
    }

    this.phase = "MOVE";
    this.renderAll();
  }

  calculateValidMoves(player, roll) {
    const moves = [];
    const { outer, inner } = getPaths(player.id);
    const opponent = this.players[1 - (player.id - 1)];

    // Entry move (only list first Yard token since all Yard tokens are equivalent)
    const yardTokens = player.tokens.filter((t) => t.state === "YARD");
    if (yardTokens.length > 0 && (roll === 1 || roll === 4 || roll === 8)) {
      moves.push({
        token: yardTokens[0],
        fromCoord: null,
        toCoord: [...player.startCoord],
        targetZone: "OUTER",
        targetIndex: 0,
        isEntry: true,
        isCapture: false,
        capturedTokens: [],
        reachesHome: false,
        entersInner: false,
      });
    }

    // Active tokens
    const activeTokens = player.tokens.filter((t) => t.state === "ACTIVE");
    for (const token of activeTokens) {
      const sim = this.simulateStep(token, roll, player.hasCaptured, outer, inner);
      if (!sim) continue;

      let isCapture = false;
      let capturedTokens = [];
      if (!isSafe(sim.destCoord)) {
        const oppHere = opponent.tokens.filter(
          (ot) => ot.state === "ACTIVE" && ot.coord && coordKey(ot.coord) === coordKey(sim.destCoord)
        );
        if (oppHere.length > 0) {
          isCapture = true;
          capturedTokens = oppHere;
        }
      }

      moves.push({
        token,
        fromCoord: [...token.coord],
        toCoord: sim.destCoord,
        targetZone: sim.zone,
        targetIndex: sim.index,
        isEntry: false,
        isCapture,
        capturedTokens,
        reachesHome: sim.reachesHome,
        entersInner: sim.enteredInner,
      });
    }

    return moves;
  }

  simulateStep(token, roll, hasCaptured, outerPath, innerPath) {
    let zone = token.zone;
    let index = token.index;
    let enteredInner = false;

    for (let s = 0; s < roll; s++) {
      if (zone === "OUTER") {
        if (index === 15) {
          if (hasCaptured) {
            zone = "INNER";
            index = 0;
            enteredInner = true;
          } else {
            index = 0; // Loop outer track
          }
        } else {
          index += 1;
        }
      } else if (zone === "INNER") {
        if (index === 7) {
          zone = "HOME";
          index = 0;
        } else {
          index += 1;
        }
      } else if (zone === "HOME") {
        return null; // Overshot Home
      }
    }

    if (zone === "OUTER") {
      return { zone, index, destCoord: [...outerPath[index]], reachesHome: false, enteredInner };
    }
    if (zone === "INNER") {
      return { zone, index, destCoord: [...innerPath[index]], reachesHome: false, enteredInner };
    }
    if (zone === "HOME") {
      return { zone, index, destCoord: [...HOME_COORD], reachesHome: true, enteredInner };
    }
    return null;
  }

  executeMove(move) {
    if (this.phase !== "MOVE") return;

    const player = this.currentPlayer;
    const token = move.token;
    let extraFromAction = false;

    if (move.isEntry) {
      token.state = "ACTIVE";
      token.zone = "OUTER";
      token.index = 0;
      token.coord = [...move.toCoord];
      this.sfx.move();
      this.addLog(`${player.name} entered Token #${token.num} onto (${move.toCoord[0]}, ${move.toCoord[1]}).`, "info");
    } else if (move.reachesHome) {
      token.state = "HOME";
      token.zone = "HOME";
      token.index = 0;
      token.coord = [...HOME_COORD];
      extraFromAction = true;
      this.sfx.home();
      this.addLog(`★ ${player.name}'s Token #${token.num} reached HOME!`, "home");
    } else {
      token.state = "ACTIVE";
      token.zone = move.targetZone;
      token.index = move.targetIndex;
      token.coord = [...move.toCoord];
      this.sfx.move();
      this.addLog(
        `${player.name} moved Token #${token.num} to (${move.toCoord[0]}, ${move.toCoord[1]}).`,
        "info"
      );
    }

    if (move.isCapture && move.capturedTokens.length > 0) {
      this.sfx.capture();
      for (const ct of move.capturedTokens) {
        ct.state = "YARD";
        ct.zone = "YARD";
        ct.index = -1;
        ct.coord = null;
        player.totalCuts += 1;
        this.addLog(
          `⚔ CUT! ${player.name} captured Player ${ct.playerId}'s Token #${ct.num}!`,
          "cut"
        );
      }
      if (!player.hasCaptured) {
        player.hasCaptured = true;
        this.addLog(`🔓 ${player.name} unlocked the Inner Ring!`, "bonus");
      }
      extraFromAction = true;
    }

    // Check Win Condition
    const homeCount = player.tokens.filter((t) => t.state === "HOME").length;
    if (homeCount === 4) {
      this.phase = "OVER";
      this.validMoves = [];
      this.renderAll();
      this.showWinner(player);
      return;
    }

    const earnedExtra = this.isBonusRoll || extraFromAction;
    this.validMoves = [];

    if (earnedExtra) {
      this.phase = "ROLL";
      this.addLog(`★ Extra turn awarded to ${player.name}!`, "bonus");
    } else {
      this.advanceTurn();
    }

    this.renderAll();
  }

  advanceTurn() {
    this.currentPlayerIdx = 1 - this.currentPlayerIdx;
    this.turnNumber += 1;
    this.phase = "ROLL";
    this.currentRoll = null;
    this.isBonusRoll = false;
    this.validMoves = [];
    this.renderAll();
  }

  showWinner(player) {
    this.sfx.win();
    document.getElementById("win-title").textContent = `${player.name} Wins!`;
    document.getElementById("stat-turns").textContent = String(this.turnNumber);
    document.getElementById("stat-rolls").textContent = String(player.totalRolls);
    document.getElementById("stat-cuts").textContent = String(player.totalCuts);
    this.winModal.classList.remove("hidden");
  }

  addLog(message, type = "info") {
    const li = document.createElement("li");
    li.className = `log-item log-${type}`;
    li.textContent = message;
    this.matchLog.prepend(li);
  }

  highlightDestination(move, active) {
    const key = coordKey(move.toCoord);
    const cellObj = this.cellEls[key];
    if (!cellObj) return;
    if (active) {
      cellObj.cell.classList.add("dest-highlight");
      if (move.isCapture) cellObj.cell.classList.add("capture-highlight");
    } else {
      cellObj.cell.classList.remove("dest-highlight", "capture-highlight");
    }
  }

  renderAll() {
    this.renderPlayerCards();
    this.renderBoardTokens();
    this.renderBannerAndControls();
    this.renderMovesList();
  }

  renderPlayerCards() {
    this.players.forEach((p, idx) => {
      const card = document.getElementById(`card-p${p.id}`);
      const badge = document.getElementById(`p${p.id}-turn-badge`);
      const nameEl = document.getElementById(`p${p.id}-name-display`);
      const gateEl = document.getElementById(`p${p.id}-gate-status`);
      const homeEl = document.getElementById(`p${p.id}-home-count`);
      const cutsEl = document.getElementById(`p${p.id}-cuts-count`);
      const yardEl = document.getElementById(`p${p.id}-yard`);

      nameEl.textContent = p.name;
      const isActive = idx === this.currentPlayerIdx && this.phase !== "OVER";
      card.classList.toggle("active-turn", isActive);
      badge.classList.toggle("hidden", !isActive);

      if (p.hasCaptured) {
        gateEl.textContent = "🔓 Unlocked";
        gateEl.className = "gate-unlocked";
      } else {
        gateEl.textContent = "🔒 Locked (Need 1 Cut)";
        gateEl.className = "gate-locked";
      }

      const homeCount = p.tokens.filter((t) => t.state === "HOME").length;
      homeEl.textContent = `${homeCount}/4`;
      cutsEl.textContent = String(p.totalCuts);

      // Render Yard Tokens
      yardEl.innerHTML = "";
      const yardTokens = p.tokens.filter((t) => t.state === "YARD");
      yardTokens.forEach((t) => {
        const tokEl = this.createTokenElement(t);
        // Check if this yard token is selectable
        const entryMove = this.phase === "MOVE" && p.id === this.currentPlayer.id
          ? this.validMoves.find((m) => m.isEntry && m.token.num === t.num)
          : null;
        if (entryMove) {
          tokEl.classList.add("selectable");
          tokEl.title = "Click to enter board";
          tokEl.addEventListener("mouseenter", () => this.highlightDestination(entryMove, true));
          tokEl.addEventListener("mouseleave", () => this.highlightDestination(entryMove, false));
          tokEl.addEventListener("click", () => this.executeMove(entryMove));
        }
        yardEl.appendChild(tokEl);
      });
    });
  }

  renderBoardTokens() {
    // Clear all board cells
    Object.values(this.cellEls).forEach(({ cell, tokensWrap }) => {
      tokensWrap.innerHTML = "";
      cell.classList.remove("dest-highlight", "capture-highlight");
    });

    // Place ACTIVE and HOME tokens
    for (const p of this.players) {
      for (const t of p.tokens) {
        if ((t.state === "ACTIVE" || t.state === "HOME") && t.coord) {
          const key = coordKey(t.coord);
          const cellObj = this.cellEls[key];
          if (!cellObj) continue;

          const tokEl = this.createTokenElement(t);
          const matchingMove =
            this.phase === "MOVE" && p.id === this.currentPlayer.id
              ? this.validMoves.find((m) => !m.isEntry && m.token.num === t.num)
              : null;

          if (matchingMove) {
            tokEl.classList.add("selectable");
            tokEl.title = `Move Token #${t.num} to (${matchingMove.toCoord[0]}, ${matchingMove.toCoord[1]})`;
            tokEl.addEventListener("mouseenter", () => this.highlightDestination(matchingMove, true));
            tokEl.addEventListener("mouseleave", () => this.highlightDestination(matchingMove, false));
            tokEl.addEventListener("click", () => this.executeMove(matchingMove));
          }

          cellObj.tokensWrap.appendChild(tokEl);
        }
      }
    }
  }

  createTokenElement(token) {
    const el = document.createElement("div");
    el.className = `token p${token.playerId}`;
    el.textContent = String(token.num);
    return el;
  }

  renderBannerAndControls() {
    const p = this.currentPlayer;
    this.turnBanner.className = `turn-banner p${p.id}-banner`;

    if (this.phase === "ROLL") {
      this.turnBannerText.textContent = `Turn ${this.turnNumber}: ${p.name}'s Turn — Toss the Cowrie Shells!`;
      this.btnRoll.disabled = false;
    } else if (this.phase === "MOVE") {
      this.turnBannerText.textContent = `${p.name} rolled ${this.currentRoll} — Select a highlighted token to move!`;
      this.btnRoll.disabled = true;
    } else if (this.phase === "WAIT") {
      this.turnBannerText.textContent = `No valid moves for ${p.name}. Passing turn...`;
      this.btnRoll.disabled = true;
    } else {
      this.turnBannerText.textContent = `Match Over — ${p.name} is Victorious!`;
      this.btnRoll.disabled = true;
    }
  }

  renderMovesList() {
    this.movesList.innerHTML = "";

    if (this.phase === "ROLL") {
      this.movesList.innerHTML = `<div class="empty-moves">Toss the cowrie shells to see available moves.</div>`;
      return;
    }

    if (this.validMoves.length === 0) {
      this.movesList.innerHTML = `<div class="empty-moves">No valid moves available for this roll.</div>`;
      return;
    }

    this.validMoves.forEach((move, idx) => {
      const btn = document.createElement("button");
      btn.className = "move-btn";

      const leftSpan = document.createElement("span");
      if (move.isEntry) {
        leftSpan.textContent = `${idx + 1}. Enter Token #${move.token.num} → (${move.toCoord[0]}, ${move.toCoord[1]})`;
      } else {
        leftSpan.textContent = `${idx + 1}. Token #${move.token.num}: (${move.fromCoord[0]},${move.fromCoord[1]}) → (${move.toCoord[0]},${move.toCoord[1]})`;
      }
      btn.appendChild(leftSpan);

      if (move.reachesHome) {
        const tag = document.createElement("span");
        tag.className = "move-tag tag-home";
        tag.textContent = "★ HOME";
        btn.appendChild(tag);
      } else if (move.isCapture) {
        const tag = document.createElement("span");
        tag.className = "move-tag tag-cut";
        tag.textContent = "⚔ CUT!";
        btn.appendChild(tag);
      } else if (move.entersInner) {
        const tag = document.createElement("span");
        tag.className = "move-tag tag-inner";
        tag.textContent = "↗ Inner";
        btn.appendChild(tag);
      } else if (move.isEntry) {
        const tag = document.createElement("span");
        tag.className = "move-tag tag-entry";
        tag.textContent = "Enter";
        btn.appendChild(tag);
      }

      btn.addEventListener("mouseenter", () => this.highlightDestination(move, true));
      btn.addEventListener("mouseleave", () => this.highlightDestination(move, false));
      btn.addEventListener("click", () => this.executeMove(move));

      this.movesList.appendChild(btn);
    });
  }
}

window.addEventListener("DOMContentLoaded", () => {
  new ChowkaBaraWeb();
});


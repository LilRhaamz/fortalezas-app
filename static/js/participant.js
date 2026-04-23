/* Taller de Fortalezas – Cliente participante */
(function () {
    const P = window.PARTICIPANT || {};
    const STRENGTHS = P.strengths || [];
    const BY_ID = Object.fromEntries(STRENGTHS.map(s => [s.id, s]));

    const socket = io({ transports: ['websocket', 'polling'] });

    // Secciones por fase
    const sections = {};
    document.querySelectorAll('.phase-card').forEach(el => {
        sections[el.dataset.phase] = el;
    });

    let currentPhase = 'lobby';
    let myGroupId = null;
    let myStrengthVotes = [];
    let myScenarioVote = null;
    let lastState = null;

    function showPhase(phase) {
        currentPhase = phase;
        Object.entries(sections).forEach(([k, el]) => {
            el.classList.toggle('hidden', k !== phase);
        });
    }

    socket.on('connect', () => {
        socket.emit('participant_hello', { name: P.name, token: P.token });
    });

    socket.on('personal_update', (data) => {
        myGroupId = data.group_id || null;
        myStrengthVotes = data.my_strength_votes || [];
        myScenarioVote = data.my_scenario_vote || null;
        renderStrengthChips();
        renderScenarioChips();
        renderGroupLabel();
    });

    socket.on('state_update', (state) => {
        lastState = state;
        renderState(state);
    });

    socket.on('group_tally', ({ group_id, tally }) => {
        if (group_id !== myGroupId) return;
        updateTallyBadges(tally);
    });

    socket.on('force_reload', () => {
        window.location.href = '/logout';
    });

    function renderState(state) {
        showPhase(state.phase);
        // Lobby count
        const lobbyCount = document.getElementById('lobby-count');
        if (lobbyCount) animateNumber(lobbyCount, state.total_participants || 0);

        // Selección de fortalezas
        if (state.phase === 'strength_selection') {
            const target = document.getElementById('ss-target');
            const limit = document.getElementById('ss-limit');
            if (target) target.textContent = state.num_strengths;
            if (limit) limit.textContent = state.num_strengths;
            renderGroupLabel();
            renderGroupMembers();
            renderStrengthChips();
        }

        // Escenarios
        if (state.phase === 'scenarios') {
            const tag = document.getElementById('sc-tag');
            const text = document.getElementById('sc-text');
            if (tag) tag.textContent = `Escenario ${state.current_scenario + 1} / ${state.num_scenarios}`;
            if (text) text.textContent = state.current_scenario_text || '—';
            renderScenarioChips();
            renderGroupLabel();
        }

        // Resultados
        if (state.phase === 'results') {
            renderResults(state);
        }
    }

    function renderGroupLabel() {
        const ssLabel = document.getElementById('ss-group-label');
        const scLabel = document.getElementById('sc-group-label');
        const label = myGroupId ? `Tu grupo: Grupo ${myGroupId}` : 'Grupo';
        if (ssLabel) ssLabel.textContent = label;
        if (scLabel) scLabel.textContent = label;
    }

    function renderGroupMembers() {
        const container = document.getElementById('ss-members');
        if (!container || !lastState) return;
        const g = lastState.groups?.[myGroupId];
        container.innerHTML = '';
        if (!g) return;
        (g.members || []).forEach(n => {
            const chip = document.createElement('span');
            chip.className = 'member-chip';
            chip.textContent = n;
            container.appendChild(chip);
        });
    }

    function renderStrengthChips() {
        const grid = document.getElementById('strengths-grid');
        if (!grid) return;
        const limit = (lastState?.num_strengths) || 4;
        grid.querySelectorAll('.strength-chip').forEach(chip => {
            const id = chip.dataset.strength;
            const selected = myStrengthVotes.includes(id);
            chip.classList.toggle('selected', selected);
            // Si ya alcanzó límite y esta no está seleccionada, atenuamos pero sigue clickeable (reemplaza FIFO)
            chip.classList.toggle('disabled', false);
        });
        const hint = document.getElementById('ss-hint');
        if (hint) {
            hint.innerHTML = `Seleccionadas: <strong>${myStrengthVotes.length}/${limit}</strong>. Toca para marcar/desmarcar.`;
        }
    }

    function updateTallyBadges(tally) {
        const grid = document.getElementById('strengths-grid');
        if (!grid) return;
        grid.querySelectorAll('.strength-chip').forEach(chip => {
            const id = chip.dataset.strength;
            const badge = chip.querySelector('.chip-votes');
            const count = tally[id] || 0;
            if (badge) {
                badge.textContent = count;
                badge.dataset.count = count;
            }
        });
    }

    function renderScenarioChips() {
        const grid = document.getElementById('scenario-grid');
        if (!grid || !lastState) return;
        const group = lastState.groups?.[myGroupId];
        if (!group) { grid.innerHTML = ''; return; }
        grid.innerHTML = '';
        (group.selected || []).forEach(sid => {
            const s = BY_ID[sid];
            if (!s) return;
            const used = (group.used || []).includes(sid);
            const btn = document.createElement('button');
            btn.className = 'strength-chip' + (myScenarioVote === sid ? ' selected' : '');
            btn.dataset.strength = sid;
            btn.innerHTML = `
                <span class="chip-emoji">${s.emoji}</span>
                <span class="chip-name">${s.name}${used ? ' <small style="opacity:.6">(ya usada – 1pt)</small>' : ''}</span>
            `;
            btn.addEventListener('click', () => {
                socket.emit('vote_scenario', { strength_id: sid });
            });
            grid.appendChild(btn);
        });
    }

    function renderResults(state) {
        const podium = document.getElementById('results-podium');
        if (!podium) return;
        podium.innerHTML = '';
        const groups = Object.values(state.groups || {}).sort((a, b) => b.score - a.score);
        groups.forEach((g, i) => {
            const row = document.createElement('div');
            row.className = 'podium-row ' + (i === 0 ? 'first' : i === 1 ? 'second' : i === 2 ? 'third' : '');
            const medal = i === 0 ? '🥇' : i === 1 ? '🥈' : i === 2 ? '🥉' : `#${i + 1}`;
            const mine = (g.id === myGroupId) ? ' · ¡Tu grupo!' : '';
            row.innerHTML = `
                <div class="podium-pos">${medal}</div>
                <div class="podium-name">Grupo ${g.id}${mine}<br><small style="opacity:.7;font-weight:500">${(g.members || []).join(', ')}</small></div>
                <div class="podium-score">${g.score} pts</div>
            `;
            podium.appendChild(row);
        });
        const msg = document.getElementById('results-msg');
        if (msg && groups[0]) {
            const winner = groups[0];
            const tied = groups.filter(g => g.score === winner.score);
            if (tied.length > 1) {
                msg.textContent = `¡Empate técnico entre ${tied.length} grupos con ${winner.score} puntos!`;
            } else {
                msg.textContent = `¡Grupo ${winner.id} ganó con ${winner.score} puntos! 🎉`;
            }
        }
    }

    // Click handlers: fortalezas (fase de selección)
    document.getElementById('strengths-grid')?.addEventListener('click', (e) => {
        const btn = e.target.closest('.strength-chip');
        if (!btn || currentPhase !== 'strength_selection') return;
        socket.emit('vote_strength', { strength_id: btn.dataset.strength });
    });

    function animateNumber(el, target) {
        const current = parseInt(el.textContent) || 0;
        if (current === target) return;
        const step = target > current ? 1 : -1;
        const diff = Math.abs(target - current);
        const stepTime = Math.max(20, Math.min(80, 400 / Math.max(1, diff)));
        let v = current;
        const iv = setInterval(() => {
            v += step;
            el.textContent = v;
            if (v === target) clearInterval(iv);
        }, stepTime);
    }
})();

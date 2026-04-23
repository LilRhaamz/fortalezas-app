/* Taller de Fortalezas – Cliente facilitador */
(function () {
    const STRENGTHS = window.STRENGTHS || [];
    const BY_ID = Object.fromEntries(STRENGTHS.map(s => [s.id, s]));

    const socket = io({ transports: ['websocket', 'polling'] });

    const sections = {};
    document.querySelectorAll('.fac-card').forEach(el => {
        sections[el.dataset.phase] = el;
    });

    const phaseIndicator = document.getElementById('phase-indicator');
    let lastState = null;
    const tallies = {}; // group_id -> {strength_id: count}

    const PHASE_LABEL = {
        lobby: 'Lobby',
        strength_selection: 'Seleccionando fortalezas',
        scenarios: 'Escenarios',
        results: 'Resultados',
    };

    function showPhase(phase) {
        Object.entries(sections).forEach(([k, el]) => {
            el.classList.toggle('hidden', k !== phase);
        });
        if (phaseIndicator) phaseIndicator.textContent = PHASE_LABEL[phase] || phase;
    }

    socket.on('connect', () => {
        socket.emit('facilitator_hello');
    });

    socket.on('facilitator_denied', () => {
        window.location.href = '/facilitador';
    });

    socket.on('state_update', (state) => {
        lastState = state;
        render();
    });

    socket.on('group_tally', ({ group_id, tally }) => {
        tallies[group_id] = tally;
        render();
    });

    function render() {
        if (!lastState) return;
        showPhase(lastState.phase);

        // Lobby
        if (lastState.phase === 'lobby') {
            const count = lastState.total_participants || 0;
            const numEl = document.getElementById('fac-participant-count');
            if (numEl) animateNumber(numEl, count);
            const list = document.getElementById('fac-participant-list');
            if (list) {
                list.innerHTML = '';
                (lastState.lobby_names || []).forEach(n => {
                    const chip = document.createElement('span');
                    chip.className = 'p-chip';
                    chip.textContent = '👤 ' + n;
                    list.appendChild(chip);
                });
            }
            // Habilitar/deshabilitar botones modo
            document.querySelectorAll('.mode-btn').forEach(btn => {
                btn.disabled = count === 0;
            });
        }

        // Strength selection
        if (lastState.phase === 'strength_selection') {
            renderStrengthGroups();
        }

        // Scenarios
        if (lastState.phase === 'scenarios') {
            const tag = document.getElementById('fac-sc-tag');
            const text = document.getElementById('fac-sc-text');
            if (tag) tag.textContent = `Escenario ${lastState.current_scenario + 1} / ${lastState.num_scenarios}`;
            if (text) text.textContent = lastState.current_scenario_text || '—';
            renderScenarioGroups();
        }

        // Results
        if (lastState.phase === 'results') {
            renderResults();
        }
    }

    function renderStrengthGroups() {
        const container = document.getElementById('fac-strength-groups');
        if (!container) return;
        container.innerHTML = '';
        Object.values(lastState.groups || {}).sort((a, b) => a.id - b.id).forEach(g => {
            const tally = tallies[g.id] || {};
            const entries = Object.entries(tally).sort((a, b) => b[1] - a[1]);
            const target = lastState.num_strengths;
            const leaders = new Set(entries.slice(0, target).map(e => e[0]));
            const card = document.createElement('div');
            card.className = `group-card g${g.id}`;
            card.innerHTML = `
                <h3>Grupo ${g.id} <span class="score-pill">${g.size} personas</span></h3>
                <div class="members-line">${(g.members || []).join(' · ')}</div>
                <div class="tally-list">
                    ${entries.length === 0
                        ? '<div style="color:#8b82a8;font-size:13px;padding:8px">Aún no hay votos…</div>'
                        : entries.map(([sid, count]) => {
                            const s = BY_ID[sid];
                            if (!s) return '';
                            const leader = leaders.has(sid) ? ' leader' : '';
                            return `<div class="tally-row${leader}">
                                <span class="tally-emoji">${s.emoji}</span>
                                <span class="tally-name">${s.name}</span>
                                <span class="tally-count">${count}</span>
                            </div>`;
                        }).join('')
                    }
                </div>
            `;
            container.appendChild(card);
        });
    }

    function renderScenarioGroups() {
        const container = document.getElementById('fac-scenario-groups');
        if (!container) return;
        container.innerHTML = '';
        Object.values(lastState.groups || {}).sort((a, b) => a.id - b.id).forEach(g => {
            const tally = tallies[g.id] || {};
            // El grupo sólo puede votar sus 'selected'
            const rows = (g.selected || []).map(sid => {
                const s = BY_ID[sid];
                if (!s) return null;
                const count = tally[sid] || 0;
                const used = (g.used || []).includes(sid);
                return { sid, s, count, used };
            }).filter(Boolean);
            const maxCount = Math.max(0, ...rows.map(r => r.count));
            const card = document.createElement('div');
            card.className = `group-card g${g.id}`;
            card.innerHTML = `
                <h3>Grupo ${g.id} <span class="score-pill">${g.score} pts</span></h3>
                <div class="members-line">${(g.members || []).join(' · ')}</div>
                <div class="tally-list">
                    ${rows.map(r => {
                        const leader = (maxCount > 0 && r.count === maxCount) ? ' leader' : '';
                        const usedCls = r.used ? ' used' : '';
                        return `<div class="tally-row${leader}${usedCls}">
                            <span class="tally-emoji">${r.s.emoji}</span>
                            <span class="tally-name">${r.s.name}${r.used ? ' · <small>ya usada</small>' : ''}</span>
                            <span class="tally-count">${r.count}</span>
                        </div>`;
                    }).join('')}
                </div>
            `;
            container.appendChild(card);
        });
    }

    function renderResults() {
        const podium = document.getElementById('fac-podium');
        if (podium) {
            podium.innerHTML = '';
            const groups = Object.values(lastState.groups || {}).sort((a, b) => b.score - a.score);
            groups.forEach((g, i) => {
                const row = document.createElement('div');
                row.className = 'podium-row ' + (i === 0 ? 'first' : i === 1 ? 'second' : i === 2 ? 'third' : '');
                const medal = i === 0 ? '🥇' : i === 1 ? '🥈' : i === 2 ? '🥉' : `#${i + 1}`;
                row.innerHTML = `
                    <div class="podium-pos">${medal}</div>
                    <div class="podium-name">Grupo ${g.id}<br><small style="opacity:.7;font-weight:500">${(g.members || []).join(', ')}</small></div>
                    <div class="podium-score">${g.score} pts</div>
                `;
                podium.appendChild(row);
            });
        }
        const history = document.getElementById('fac-history');
        if (history) {
            history.innerHTML = '';
            (lastState.scenario_results || []).forEach((r, idx) => {
                const row = document.createElement('div');
                row.className = 'history-row';
                const picks = Object.entries(r.picks || {}).sort((a, b) => a[0] - b[0]).map(([gid, p]) => {
                    const s = BY_ID[p.strength];
                    const label = s ? `${s.emoji} ${s.name}` : '—';
                    return `<span class="h-pick points-${p.points}">G${gid}: ${label} (+${p.points})</span>`;
                }).join('');
                row.innerHTML = `
                    <div class="h-scn"><strong>Escenario ${idx + 1}:</strong> ${r.scenario}</div>
                    <div class="h-picks">${picks}</div>
                `;
                history.appendChild(row);
            });
        }
    }

    // Controles
    document.querySelectorAll('.mode-btn').forEach(btn => {
        btn.addEventListener('click', () => {
            const mode = btn.dataset.mode;
            if (!lastState || lastState.total_participants === 0) {
                alert('Debe haber al menos 1 participante conectado.');
                return;
            }
            if (!confirm(`¿Iniciar Juego ${mode === 'corto' ? 'Corto (5 escenarios, 4 fortalezas)' : 'Largo (10 escenarios, 6 fortalezas)'}?`)) return;
            socket.emit('start_game', { mode });
        });
    });

    document.getElementById('btn-lock-strengths')?.addEventListener('click', () => {
        if (confirm('¿Bloquear las fortalezas más votadas y pasar a los escenarios?')) {
            socket.emit('lock_strengths');
        }
    });

    document.getElementById('btn-next-scenario')?.addEventListener('click', () => {
        socket.emit('next_scenario');
    });

    ['btn-reset-1', 'btn-reset-2', 'btn-new-game'].forEach(id => {
        document.getElementById(id)?.addEventListener('click', () => {
            if (confirm('¿Reiniciar partida? Los participantes quedan en el lobby.')) {
                socket.emit('reset_game');
            }
        });
    });

    ['btn-kick-all', 'btn-kick-all-2'].forEach(id => {
        document.getElementById(id)?.addEventListener('click', () => {
            if (confirm('¿Expulsar a todos los participantes y reiniciar?')) {
                socket.emit('kick_all');
            }
        });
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

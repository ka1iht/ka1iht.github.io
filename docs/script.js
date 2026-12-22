(function () {
  'use strict';

  const storageKey = 'theme-preference';
  const root = document.documentElement;
  const picker = document.querySelector('.theme-picker');
  const options = document.querySelectorAll('[data-theme-value]');
  const labels = document.querySelectorAll('[data-theme-label]');
  const themeNames = { system: 'System', light: 'Light', dark: 'Dark' };

  function savedTheme() {
    try {
      const value = localStorage.getItem(storageKey);
      return themeNames[value] ? value : 'system';
    } catch (error) {
      return 'system';
    }
  }

  function syncThemeColor(theme) {
    const meta = document.querySelector('meta[name="theme-color"]');
    if (!meta) return;
    const prefersDark = window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches;
    const isDark = theme === 'dark' || (theme === 'system' && prefersDark);
    meta.setAttribute('content', isDark ? '#131412' : '#f5f5f2');
  }

  function applyTheme(theme, save) {
    const chosenTheme = themeNames[theme] ? theme : 'system';
    root.dataset.theme = chosenTheme;
    syncThemeColor(chosenTheme);

    options.forEach(function (option) {
      option.setAttribute('aria-pressed', String(option.dataset.themeValue === chosenTheme));
    });
    labels.forEach(function (label) {
      label.textContent = themeNames[chosenTheme];
    });

    if (save) {
      try {
        localStorage.setItem(storageKey, chosenTheme);
      } catch (error) {
        // The theme still works for this visit if storage is unavailable.
      }
    }
  }

  applyTheme(savedTheme(), false);

  options.forEach(function (option) {
    option.addEventListener('click', function () {
      applyTheme(option.dataset.themeValue, true);
      if (picker) picker.removeAttribute('open');
    });
  });

  document.addEventListener('click', function (event) {
    if (picker && picker.open && !picker.contains(event.target)) {
      picker.removeAttribute('open');
    }
  });

  document.addEventListener('keydown', function (event) {
    if (event.key === 'Escape' && picker && picker.open) {
      picker.removeAttribute('open');
      const summary = picker.querySelector('summary');
      if (summary) summary.focus();
    }
  });

  if (window.matchMedia) {
    const colorSchemeQuery = window.matchMedia('(prefers-color-scheme: dark)');
    const onSchemeChange = function () {
      if (root.dataset.theme === 'system') syncThemeColor('system');
    };
    if (colorSchemeQuery.addEventListener) {
      colorSchemeQuery.addEventListener('change', onSchemeChange);
    } else if (colorSchemeQuery.addListener) {
      colorSchemeQuery.addListener(onSchemeChange);
    }
  }

  window.addEventListener('storage', function (event) {
    if (event.key === storageKey) applyTheme(savedTheme(), false);
  });

  const yearEl = document.getElementById('year');
  if (yearEl) yearEl.textContent = new Date().getFullYear();

  /* Top scroll-progress hairline (portfolio & blog) */
  const progressBar = document.getElementById('scroll-progress-bar');
  if (progressBar) {
    function updateScrollProgress() {
      const max = Math.max(1, document.documentElement.scrollHeight - window.innerHeight);
      const ratio = Math.min(1, Math.max(0, window.scrollY / max));
      progressBar.style.width = (ratio * 100).toFixed(2) + '%';
    }
    window.addEventListener('scroll', updateScrollProgress, { passive: true });
    window.addEventListener('resize', updateScrollProgress);
    updateScrollProgress();
  }

  /* Interactive Hero System Topology Canvas (home page only) */
  const canvas = document.getElementById('system-canvas');
  const reducedMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  /* Progressive blur-fade scroll reveals */
  const revealSections = Array.from(document.querySelectorAll('.reveal'));
  if (revealSections.length && 'IntersectionObserver' in window && !reducedMotion) {
    root.classList.add('js-reveal');
    const revealObserver = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (entry.isIntersecting) {
          entry.target.classList.add('is-in');
          revealObserver.unobserve(entry.target);
        }
      });
    }, { threshold: 0.01, rootMargin: '0px 0px 40px 0px' });
    revealSections.forEach(function (sec) {
      if (sec.getBoundingClientRect().top < window.innerHeight * 0.95) {
        sec.classList.add('is-in');
      } else {
        revealObserver.observe(sec);
      }
    });
  } else {
    revealSections.forEach(function (sec) { sec.classList.add('is-in'); });
  }

  if (canvas && canvas.getContext) {
    const ctx = canvas.getContext('2d');

  const nodes = [
    { id: 'llm', label: 'LLM', rx: 0.24, ry: 0.24, domain: 'llm', desc: 'Local GGUF inference tunneling & OpenAI-compatible gateways (local-llm-server).', meta: 'LLAMA.CPP · PYTHON' },
    { id: 'rag', label: 'RAG', rx: 0.72, ry: 0.22, domain: 'rag', desc: 'Agentic and multimodal retrieval workflows with LangChain & Streamlit (py-langchain).', meta: 'LANGCHAIN · AGENTS' },
    { id: 'cloud', label: 'CLOUD', rx: 0.20, ry: 0.56, domain: 'cloud', desc: 'Multi-cloud infrastructure across AWS, GCP, and Azure with secure networking.', meta: 'AWS · GCP · AZURE' },
    { id: 'iac', label: 'K8S·IAC', rx: 0.52, ry: 0.50, domain: 'cloud', desc: 'Terraform modules, Kubernetes workloads, Docker, and automated dev environments.', meta: 'TERRAFORM · K8S' },
    { id: 'ai', label: 'AI / ML', rx: 0.80, ry: 0.58, domain: 'ai', desc: 'Applied AI engineering, LangGraph, MCP connectors, and PyTorch deep learning.', meta: 'PYTORCH · MCP' },
    { id: 'data', label: 'DATA', rx: 0.48, ry: 0.80, domain: 'data', desc: 'Real-time Apache Kafka + ELK pipelines (kafka-elk), BigQuery, and pgvector.', meta: 'KAFKA · ELK · SQL' }
  ];

  const edges = [
    [0, 1], [0, 2], [0, 3], [1, 3], [1, 4], [2, 3], [2, 5], [3, 4], [3, 5], [4, 5]
  ];

  const state = {
    width: 440,
    height: 460,
    pointer: { x: -999, y: -999, active: false },
    hovered: null,
    selected: null,
    packets: [],
    tick: 0
  };

  const inspectorName = document.getElementById('inspector-name');
  const inspectorDesc = document.getElementById('inspector-desc');
  const inspectorMeta = document.getElementById('inspector-meta');
  const filterBadge = document.getElementById('work-filter-badge');
  const projects = Array.from(document.querySelectorAll('.project[data-domain]'));
  const defaultCountLabel = filterBadge ? filterBadge.textContent : '(03)';

  function getThemeColors() {
    const styles = getComputedStyle(document.documentElement);
    return {
      canvas: styles.getPropertyValue('--canvas').trim() || '#f5f5f2',
      ink: styles.getPropertyValue('--ink').trim() || '#171816',
      fine: styles.getPropertyValue('--fine').trim() || '#cfcfc7',
      accent: styles.getPropertyValue('--accent').trim() || '#df5b36',
      grid: styles.getPropertyValue('--grid').trim() || 'rgba(23,24,22,0.11)'
    };
  }

  function resize() {
    const rect = canvas.parentElement.getBoundingClientRect();
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    state.width = Math.max(260, Math.round(rect.width));
    state.height = Math.max(300, Math.round(rect.height));
    canvas.width = state.width * dpr;
    canvas.height = state.height * dpr;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    nodes.forEach(function (n) {
      n.bx = n.rx * state.width;
      n.by = n.ry * state.height;
      if (typeof n.x !== 'number') { n.x = n.bx; n.y = n.by; }
    });
  }

  function spawnPacket(fromIdx, toIdx, accent) {
    state.packets.push({
      from: fromIdx,
      to: toIdx,
      t: 0,
      speed: 0.008 + Math.random() * 0.01,
      accent: Boolean(accent)
    });
  }

  function burstFrom(nodeIdx) {
    edges.forEach(function (edge) {
      if (edge[0] === nodeIdx) spawnPacket(edge[0], edge[1], true);
      if (edge[1] === nodeIdx) spawnPacket(edge[1], edge[0], true);
    });
  }

  function selectNode(node) {
    state.selected = node;
    if (!node) {
      if (inspectorName) inspectorName.textContent = 'ALL SYSTEMS';
      if (inspectorDesc) inspectorDesc.textContent = 'Click any node to inspect a domain and highlight matching work below.';
      if (inspectorMeta) inspectorMeta.textContent = 'AWS · GCP · AZURE · AI';
      if (filterBadge) filterBadge.textContent = defaultCountLabel;
      projects.forEach(function (card) {
        card.classList.remove('is-highlighted', 'is-dimmed');
      });
      return;
    }
    if (inspectorName) inspectorName.textContent = node.label;
    if (inspectorDesc) inspectorDesc.textContent = node.desc;
    if (inspectorMeta) inspectorMeta.textContent = node.meta;
    if (filterBadge) filterBadge.textContent = '(' + node.label + ')';
    let firstMatch = null;
    projects.forEach(function (card) {
      const domains = (card.dataset.domain || '').split(/\s+/);
      const match = domains.indexOf(node.domain) !== -1;
      card.classList.toggle('is-highlighted', match);
      card.classList.toggle('is-dimmed', !match);
      if (match && !firstMatch) firstMatch = card;
    });
    const projectTrack = document.getElementById('project-track');
    if (firstMatch && projectTrack) {
      const padLeft = parseFloat(getComputedStyle(projectTrack).paddingLeft) || 0;
      projectTrack.scrollTo({
        left: Math.max(0, firstMatch.offsetLeft - projectTrack.offsetLeft - padLeft),
        behavior: reducedMotion ? 'auto' : 'smooth'
      });
    }
    burstFrom(nodes.indexOf(node));
  }

  function hitTest(x, y) {
    for (let i = 0; i < nodes.length; i++) {
      if (Math.hypot(x - nodes[i].x, y - nodes[i].y) <= 32) return nodes[i];
    }
    return null;
  }

  function draw() {
    const colors = getThemeColors();
    state.tick += 0.015;
    ctx.clearRect(0, 0, state.width, state.height);

    // Subtle blueprint grid
    ctx.strokeStyle = colors.grid;
    ctx.lineWidth = 1;
    ctx.beginPath();
    for (let x = 25; x < state.width; x += 25) {
      ctx.moveTo(x + 0.5, 0);
      ctx.lineTo(x + 0.5, state.height);
    }
    for (let y = 25; y < state.height; y += 25) {
      ctx.moveTo(0, y + 0.5);
      ctx.lineTo(state.width, y + 0.5);
    }
    ctx.stroke();

    // Gentle node drift + pointer attraction
    nodes.forEach(function (n, idx) {
      const driftX = reducedMotion ? 0 : Math.cos(state.tick + idx * 1.3) * 5;
      const driftY = reducedMotion ? 0 : Math.sin(state.tick * 0.9 + idx * 1.7) * 5;
      let tx = n.bx + driftX;
      let ty = n.by + driftY;

      if (state.pointer.active && !reducedMotion) {
        const dx = state.pointer.x - tx;
        const dy = state.pointer.y - ty;
        const dist = Math.hypot(dx, dy);
        if (dist < 150 && dist > 1) {
          const pull = (1 - dist / 150) * 16;
          tx += (dx / dist) * pull;
          ty += (dy / dist) * pull;
        }
      }
      n.x += (tx - n.x) * 0.12;
      n.y += (ty - n.y) * 0.12;
    });

    const activeNode = state.hovered || state.selected;
    const activeIdx = activeNode ? nodes.indexOf(activeNode) : -1;

    // Edges
    edges.forEach(function (edge) {
      const a = nodes[edge[0]];
      const b = nodes[edge[1]];
      const connected = activeIdx !== -1 && (edge[0] === activeIdx || edge[1] === activeIdx);
      ctx.beginPath();
      ctx.moveTo(a.x, a.y);
      ctx.lineTo(b.x, b.y);
      ctx.strokeStyle = connected ? colors.accent : colors.fine;
      ctx.lineWidth = connected ? 1.75 : 1;
      ctx.stroke();
    });

    // Ambient packets
    if (!reducedMotion && Math.random() < 0.055 && state.packets.length < 22) {
      const e = edges[Math.floor(Math.random() * edges.length)];
      const rev = Math.random() > 0.5;
      spawnPacket(rev ? e[1] : e[0], rev ? e[0] : e[1], Math.random() < 0.35);
    }

    // Packets with luminous directional trails
    for (let i = state.packets.length - 1; i >= 0; i--) {
      const p = state.packets[i];
      p.t += p.speed;
      if (p.t >= 1) {
        state.packets.splice(i, 1);
        continue;
      }
      const a = nodes[p.from];
      const b = nodes[p.to];
      const px = a.x + (b.x - a.x) * p.t;
      const py = a.y + (b.y - a.y) * p.t;
      const tailT = Math.max(0, p.t - 0.14);
      const tx = a.x + (b.x - a.x) * tailT;
      const ty = a.y + (b.y - a.y) * tailT;

      const grad = ctx.createLinearGradient(tx, ty, px, py);
      grad.addColorStop(0, 'rgba(0,0,0,0)');
      grad.addColorStop(1, p.accent ? colors.accent : colors.ink);
      ctx.beginPath();
      ctx.moveTo(tx, ty);
      ctx.lineTo(px, py);
      ctx.strokeStyle = grad;
      ctx.lineWidth = p.accent ? 2.4 : 1.6;
      ctx.stroke();

      ctx.beginPath();
      ctx.arc(px, py, p.accent ? 3.8 : 2.6, 0, Math.PI * 2);
      ctx.fillStyle = p.accent ? colors.accent : colors.ink;
      ctx.fill();
    }

    // Nodes with ambient radial glow halos
    nodes.forEach(function (n, idx) {
      const isSelected = state.selected === n;
      const isHovered = state.hovered === n;
      const radius = isSelected || isHovered ? 30 : 26;

      if (isSelected || isHovered) {
        const halo = ctx.createRadialGradient(n.x, n.y, radius * 0.6, n.x, n.y, radius + 28);
        halo.addColorStop(0, colors.accent);
        halo.addColorStop(1, 'rgba(0,0,0,0)');
        ctx.save();
        ctx.globalAlpha = 0.24;
        ctx.fillStyle = halo;
        ctx.beginPath();
        ctx.arc(n.x, n.y, radius + 28, 0, Math.PI * 2);
        ctx.fill();
        ctx.restore();

        const pulseR = radius + 8 + (reducedMotion ? 0 : Math.sin(state.tick * 3 + idx) * 2.5);
        ctx.beginPath();
        ctx.arc(n.x, n.y, pulseR, 0, Math.PI * 2);
        ctx.strokeStyle = colors.accent;
        ctx.globalAlpha = 0.45;
        ctx.lineWidth = 1.2;
        ctx.stroke();
        ctx.globalAlpha = 1;
      }

      ctx.beginPath();
      ctx.arc(n.x, n.y, radius, 0, Math.PI * 2);
      ctx.fillStyle = isSelected ? colors.accent : colors.canvas;
      ctx.fill();
      ctx.strokeStyle = isSelected || isHovered ? colors.accent : colors.ink;
      ctx.lineWidth = isSelected || isHovered ? 1.8 : 1.1;
      ctx.stroke();

      ctx.fillStyle = isSelected ? colors.canvas : colors.ink;
      ctx.font = '500 10.5px "Geist Mono", monospace';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(n.label, n.x, n.y);
    });

    if (!reducedMotion) {
      requestAnimationFrame(draw);
    }
  }

  function pointerCoords(event) {
    const rect = canvas.getBoundingClientRect();
    return { x: event.clientX - rect.left, y: event.clientY - rect.top };
  }

  canvas.addEventListener('pointermove', function (event) {
    const pt = pointerCoords(event);
    state.pointer.x = pt.x;
    state.pointer.y = pt.y;
    state.pointer.active = true;
    state.hovered = hitTest(pt.x, pt.y);
    canvas.style.cursor = state.hovered ? 'pointer' : 'crosshair';
    if (reducedMotion) draw();
  });

  canvas.addEventListener('pointerleave', function () {
    state.pointer.active = false;
    state.hovered = null;
    if (reducedMotion) draw();
  });

  canvas.addEventListener('click', function (event) {
    const pt = pointerCoords(event);
    const hit = hitTest(pt.x, pt.y);
    selectNode(hit === state.selected ? null : hit);
    if (reducedMotion) draw();
  });

  const resetBtn = document.getElementById('reset-node');
  if (resetBtn) {
    resetBtn.addEventListener('click', function () {
      selectNode(null);
      if (reducedMotion) draw();
    });
  }

  const pulseBtn = document.getElementById('pulse-nodes');
  if (pulseBtn) {
    pulseBtn.addEventListener('click', function () {
      nodes.forEach(function (_, idx) { burstFrom(idx); });
      if (reducedMotion) draw();
    });
  }

  if (reducedMotion) {
    options.forEach(function (option) {
      option.addEventListener('click', function () { requestAnimationFrame(draw); });
    });
  }

  window.addEventListener('resize', function () { resize(); if (reducedMotion) draw(); });
  resize();
  draw();
  }

  /* Horizontal Project Showcase Controls (home page only) */
  const track = document.getElementById('project-track');
  if (track) {
    const trackWrap = document.getElementById('project-track-wrap');
    const prevBtn = document.getElementById('work-prev');
    const nextBtn = document.getElementById('work-next');
    const progressFill = document.getElementById('work-progress-fill');
    const hintEl = document.getElementById('work-hint');
    const cards = Array.from(track.querySelectorAll('.project'));
    const totalStr = String(cards.length).padStart(2, '0');

    function stepSize() {
      if (!cards.length) return 340;
      const gap = parseFloat(getComputedStyle(track).columnGap || getComputedStyle(track).gap) || 20;
      return cards[0].getBoundingClientRect().width + gap;
    }

    function syncTrackUI() {
      const maxScroll = Math.max(0, track.scrollWidth - track.clientWidth);
      const left = track.scrollLeft;
      const atStart = left <= 4;
      const atEnd = left >= maxScroll - 4;
      if (prevBtn) prevBtn.disabled = atStart;
      if (nextBtn) nextBtn.disabled = atEnd;
      if (trackWrap) {
        trackWrap.classList.toggle('is-scrolled-left', !atStart);
        trackWrap.classList.toggle('has-more-right', !atEnd);
      }

      const visibleRatio = track.scrollWidth > 0 ? track.clientWidth / track.scrollWidth : 1;
      const scrollRatio = maxScroll > 0 ? left / maxScroll : 0;
      const pct = Math.min(100, Math.max(visibleRatio * 100, (visibleRatio + (1 - visibleRatio) * scrollRatio) * 100));
      if (progressFill) progressFill.style.width = pct.toFixed(1) + '%';

      const idx = Math.min(cards.length, Math.max(1, Math.round(left / stepSize()) + 1));
      if (hintEl) hintEl.textContent = String(idx).padStart(2, '0') + ' / ' + totalStr + ' · SCROLL';
    }

    if (prevBtn) {
      prevBtn.addEventListener('click', function () {
        track.scrollBy({ left: -stepSize(), behavior: reducedMotion ? 'auto' : 'smooth' });
      });
    }
    if (nextBtn) {
      nextBtn.addEventListener('click', function () {
        track.scrollBy({ left: stepSize(), behavior: reducedMotion ? 'auto' : 'smooth' });
      });
    }

    track.addEventListener('keydown', function (event) {
      if (event.key === 'ArrowRight') {
        event.preventDefault();
        track.scrollBy({ left: stepSize(), behavior: reducedMotion ? 'auto' : 'smooth' });
      } else if (event.key === 'ArrowLeft') {
        event.preventDefault();
        track.scrollBy({ left: -stepSize(), behavior: reducedMotion ? 'auto' : 'smooth' });
      }
    });

    track.addEventListener('scroll', syncTrackUI, { passive: true });
    window.addEventListener('resize', syncTrackUI);
    syncTrackUI();
  }

  /* Interactive Splattered Dev Toolkit Board (home page only) */
  const stage = document.getElementById('toolkit-stage');
  if (stage) {
    const stickers = Array.from(stage.querySelectorAll('.sticker'));
    const nameEl = document.getElementById('toolkit-name');
    const noteEl = document.getElementById('toolkit-note');
    const filterBtns = Array.from(document.querySelectorAll('.toolkit-filter'));
    const shuffleBtn = document.getElementById('toolkit-shuffle');
    const shuffleSvg = shuffleBtn ? shuffleBtn.querySelector('.toolkit-shuffle__svg') : null;
    const flexQuery = window.matchMedia('(max-width: 980px)');
    const defaultName = 'hover-any-sticker';
    const defaultNote = 'Hover or click any icon above to inspect how I use it — or hit Re-splatter to remix the layout.';
    let pinned = null;
    let shuffleTimer = null;
    let spinCount = 0;

    function resetStickerOffsets() {
      stickers.forEach(function (sticker) {
        sticker.style.setProperty('--dx', '0px');
        sticker.style.setProperty('--dy', '0px');
      });
    }

    if (typeof flexQuery.addEventListener === 'function') {
      flexQuery.addEventListener('change', resetStickerOffsets);
    } else if (typeof flexQuery.addListener === 'function') {
      flexQuery.addListener(resetStickerOffsets);
    }

    function showReadout(sticker) {
      if (!sticker) {
        if (nameEl) nameEl.textContent = defaultName;
        if (noteEl) noteEl.textContent = defaultNote;
        return;
      }
      if (nameEl) nameEl.textContent = sticker.dataset.tool.toLowerCase().replace(/\s+/g, '-');
      if (noteEl) noteEl.textContent = sticker.dataset.note || '';
    }

    stickers.forEach(function (sticker) {
      sticker.addEventListener('pointerenter', function () {
        stage.classList.add('has-focus');
        showReadout(sticker);
      });
      sticker.addEventListener('pointerleave', function () {
        if (!pinned) {
          stage.classList.remove('has-focus');
          showReadout(null);
        } else {
          showReadout(pinned);
        }
      });
      sticker.addEventListener('focus', function () {
        stage.classList.add('has-focus');
        showReadout(sticker);
      });
      sticker.addEventListener('blur', function () {
        if (!pinned) {
          stage.classList.remove('has-focus');
          showReadout(null);
        }
      });
      sticker.addEventListener('click', function () {
        if (pinned === sticker) {
          sticker.classList.remove('is-pinned');
          pinned = null;
          stage.classList.remove('has-focus');
          showReadout(null);
        } else {
          if (pinned) pinned.classList.remove('is-pinned');
          pinned = sticker;
          sticker.classList.add('is-pinned');
          stage.classList.add('has-focus');
          showReadout(sticker);
        }
      });
    });

    // Pointer-reactive ambient spotlight + gentle magnetic scatter ripple
    stage.addEventListener('pointermove', function (event) {
      const rect = stage.getBoundingClientRect();
      const px = event.clientX - rect.left;
      const py = event.clientY - rect.top;
      stage.style.setProperty('--sx', px + 'px');
      stage.style.setProperty('--sy', py + 'px');

      if (reducedMotion || flexQuery.matches) return;

      stickers.forEach(function (sticker) {
        if (sticker.matches(':hover') || sticker === pinned) {
          sticker.style.setProperty('--dx', '0px');
          sticker.style.setProperty('--dy', '0px');
          return;
        }
        const sr = sticker.getBoundingClientRect();
        const cx = sr.left - rect.left + sr.width / 2;
        const cy = sr.top - rect.top + sr.height / 2;
        const dx = cx - px;
        const dy = cy - py;
        const dist = Math.hypot(dx, dy);
        if (dist > 1 && dist < 155) {
          const push = (1 - dist / 155) * 14;
          sticker.style.setProperty('--dx', ((dx / dist) * push).toFixed(1) + 'px');
          sticker.style.setProperty('--dy', ((dy / dist) * push).toFixed(1) + 'px');
        } else {
          sticker.style.setProperty('--dx', '0px');
          sticker.style.setProperty('--dy', '0px');
        }
      });
    });

    stage.addEventListener('pointerleave', function () {
      stickers.forEach(function (sticker) {
        sticker.style.setProperty('--dx', '0px');
        sticker.style.setProperty('--dy', '0px');
      });
    });

    // Category filter pills
    filterBtns.forEach(function (btn) {
      btn.addEventListener('click', function () {
        const cat = btn.dataset.cat;
        filterBtns.forEach(function (b) { b.classList.toggle('is-active', b === btn); });
        stickers.forEach(function (sticker) {
          const match = cat === 'all' || sticker.dataset.cat === cat;
          sticker.classList.toggle('is-muted', !match);
          sticker.classList.toggle('is-matched', cat !== 'all' && match);
        });
      });
    });

    // Staggered 6x6 Re-splatter shuffle (desktop absolute + FLIP DOM shuffle for flex-wrap viewports)
    if (shuffleBtn) {
      shuffleBtn.addEventListener('click', function () {
        if (shuffleSvg && !reducedMotion) {
          spinCount += 1;
          shuffleSvg.style.transform = 'rotate(' + (spinCount * 360) + 'deg)';
        }

        const isFlexLayout = flexQuery.matches || (stickers[0] && getComputedStyle(stickers[0]).position === 'static');

        const rowLayouts = [
          { y: 10, xs: [10, 26, 42, 58, 74, 90] },
          { y: 26, xs: [11, 27, 43, 57, 73, 89] },
          { y: 42, xs: [10, 26, 42, 58, 74, 90] },
          { y: 58, xs: [11, 27, 43, 57, 73, 89] },
          { y: 74, xs: [10, 26, 42, 58, 74, 90] },
          { y: 90, xs: [11, 27, 43, 57, 73, 89] }
        ];
        const innerSlots = [];
        const outerSlots = [];
        rowLayouts.forEach(function (row) {
          row.xs.forEach(function (x, colIdx) {
            const slot = { x: x, y: row.y };
            if (colIdx === 0 || colIdx === row.xs.length - 1) {
              outerSlots.push(slot);
            } else {
              innerSlots.push(slot);
            }
          });
        });
        function shuffle(arr) {
          for (let i = arr.length - 1; i > 0; i--) {
            const j = Math.floor(Math.random() * (i + 1));
            const tmp = arr[i];
            arr[i] = arr[j];
            arr[j] = tmp;
          }
        }
        shuffle(innerSlots);
        shuffle(outerSlots);

        const sorted = stickers.slice().sort(function (a, b) {
          return (b.dataset.tool || '').length - (a.dataset.tool || '').length;
        });
        const wideCount = Math.min(innerSlots.length, sorted.length);
        const wideStickers = sorted.slice(0, wideCount);
        const shortStickers = sorted.slice(wideCount);
        const assignedSlots = innerSlots.slice(0, wideCount).concat(outerSlots);
        const orderedStickers = wideStickers.concat(shortStickers);

        if (isFlexLayout) {
          const before = new Map();
          if (!reducedMotion) {
            stickers.forEach(function (sticker) {
              before.set(sticker, sticker.getBoundingClientRect());
            });
          }

          orderedStickers.forEach(function (sticker, idx) {
            const slot = assignedSlots[idx % assignedSlots.length];
            const jitterX = (Math.random() - 0.5) * 3;
            const jitterY = (Math.random() - 0.5) * 5;
            const rot = ((Math.random() - 0.5) * 16).toFixed(1);
            sticker.style.setProperty('--x', Math.min(91, Math.max(9, slot.x + jitterX)).toFixed(1) + '%');
            sticker.style.setProperty('--y', Math.min(92, Math.max(8, slot.y + jitterY)).toFixed(1) + '%');
            sticker.style.setProperty('--rot', rot + 'deg');
          });

          const domOrder = stickers.slice();
          const prevFirst = stage.firstElementChild;
          shuffle(domOrder);
          if (domOrder.length > 1 && domOrder[0] === prevFirst) {
            shuffle(domOrder);
          }

          const frag = document.createDocumentFragment();
          domOrder.forEach(function (sticker) {
            frag.appendChild(sticker);
          });
          stage.appendChild(frag);

          if (!reducedMotion) {
            stickers.forEach(function (sticker) {
              sticker.style.transition = 'none';
              sticker.style.setProperty('--dx', '0px');
              sticker.style.setProperty('--dy', '0px');
            });

            const after = new Map();
            stickers.forEach(function (sticker) {
              after.set(sticker, sticker.getBoundingClientRect());
            });

            stickers.forEach(function (sticker) {
              const prev = before.get(sticker);
              const next = after.get(sticker);
              if (prev && next) {
                sticker.style.setProperty('--dx', (prev.left - next.left).toFixed(1) + 'px');
                sticker.style.setProperty('--dy', (prev.top - next.top).toFixed(1) + 'px');
              }
            });

            void stage.offsetHeight;

            if (shuffleTimer) window.clearTimeout(shuffleTimer);
            stage.classList.add('is-shuffling');
            stickers.forEach(function (sticker) {
              sticker.style.transition = '';
              sticker.style.setProperty('--dx', '0px');
              sticker.style.setProperty('--dy', '0px');
            });
            shuffleTimer = window.setTimeout(function () {
              stage.classList.remove('is-shuffling');
              shuffleTimer = null;
            }, 460);
          } else {
            resetStickerOffsets();
          }
          return;
        }

        orderedStickers.forEach(function (sticker, idx) {
          const slot = assignedSlots[idx % assignedSlots.length];
          const jitterX = (Math.random() - 0.5) * 3;
          const jitterY = (Math.random() - 0.5) * 5;
          const rot = ((Math.random() - 0.5) * 16).toFixed(1);
          sticker.style.setProperty('--x', Math.min(91, Math.max(9, slot.x + jitterX)).toFixed(1) + '%');
          sticker.style.setProperty('--y', Math.min(92, Math.max(8, slot.y + jitterY)).toFixed(1) + '%');
          sticker.style.setProperty('--rot', rot + 'deg');
          sticker.style.setProperty('--dx', '0px');
          sticker.style.setProperty('--dy', '0px');
        });
      });
    }
  }

  /* Reactive cursor spotlight on Hobby cards (home page only) */
  document.querySelectorAll('.hobby-card').forEach(function (card) {
    card.addEventListener('pointermove', function (event) {
      const rect = card.getBoundingClientRect();
      card.style.setProperty('--hx', (event.clientX - rect.left).toFixed(1) + 'px');
      card.style.setProperty('--hy', (event.clientY - rect.top).toFixed(1) + 'px');
    });
  });

  /* Interactive 3-photo portrait card switcher (About section) */
  const portraitCard = document.getElementById('portrait-card');
  if (portraitCard) {
    const portraitStage = document.getElementById('portrait-stage');
    const slides = Array.from(portraitCard.querySelectorAll('.portrait-slide'));
    const thumbs = Array.from(portraitCard.querySelectorAll('.portrait-thumb'));
    const counterEl = document.getElementById('portrait-counter');
    const labelEl = document.getElementById('portrait-label');
    const captionEl = document.getElementById('portrait-caption');
    const totalStr = String(slides.length).padStart(2, '0');
    let activeIndex = 0;

    function showSlide(nextIdx) {
      if (!slides.length) return;
      activeIndex = ((nextIdx % slides.length) + slides.length) % slides.length;
      const activeSlide = slides[activeIndex];

      slides.forEach(function (slide, idx) {
        slide.classList.toggle('is-active', idx === activeIndex);
      });
      thumbs.forEach(function (thumb, idx) {
        const isCurrent = idx === activeIndex;
        thumb.classList.toggle('is-active', isCurrent);
        thumb.setAttribute('aria-pressed', String(isCurrent));
      });

      if (counterEl) counterEl.textContent = String(activeIndex + 1).padStart(2, '0') + ' / ' + totalStr;
      if (labelEl) labelEl.textContent = activeSlide.dataset.label || '';
      if (captionEl) captionEl.textContent = activeSlide.dataset.caption || '';
      if (portraitStage) {
        portraitStage.setAttribute('aria-label', 'Cycle portrait photos (currently ' + (activeIndex + 1) + ' of ' + slides.length + ')');
      }
    }

    if (portraitStage) {
      portraitStage.addEventListener('click', function () {
        showSlide(activeIndex + 1);
      });
      portraitStage.addEventListener('keydown', function (event) {
        if (event.key === 'Enter' || event.key === ' ' || event.key === 'ArrowRight') {
          event.preventDefault();
          showSlide(activeIndex + 1);
        } else if (event.key === 'ArrowLeft') {
          event.preventDefault();
          showSlide(activeIndex - 1);
        }
      });
    }

    thumbs.forEach(function (thumb) {
      thumb.addEventListener('click', function () {
        showSlide(Number(thumb.dataset.slide));
      });
    });

    showSlide(0);
  }
}());

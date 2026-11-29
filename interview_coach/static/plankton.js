/* Copyright 2026 Konstantinos Geles */
/* SPDX-License-Identifier: Apache-2.0 */
// =============================================================================
// PLANKTON: bioluminescent footer particles
// =============================================================================
// Canvas-based particle system evoking bioluminescent organisms drifting
// in the deep ocean abyss. 18 teal-cyan color palette.
// Organic irregular shapes, motion trail glow, warm near-black darkness.
// 45 particles, runs at 60fps, zero dependencies, respects reduced motion.
// =============================================================================
(function () {
  "use strict";

  var container = document.getElementById("plankton-canvas");
  if (!container) return;

  var canvas = document.createElement("canvas");
  container.appendChild(canvas);
  var ctx = canvas.getContext("2d");
  var w = 0, h = 0;
  var running = true;
  var booted = false;

  var count = 45;
  var particles = [];
  var frameCount = 0;

  // Per-particle color generators — 18 teal-cyan colors
  // Bright range for tailed/active particles
  // Interview Coach: coral-rose palette instead of the site's teal
  var brightTeals = [
    "rgba(240, 136, 136, ",  // Bright Coral Light
    "rgba(232, 144, 144, ",  // Coral Rose Light
    "rgba(224, 96, 96, ",    // Bright Coral
    "rgba(240, 152, 144, ",  // Salmon Light
    "rgba(212, 106, 106, ",  // Coral Rose
    "rgba(217, 117, 107, ",  // Salmon Coral
    "rgba(255, 160, 140, ",  // Peach Coral
  ];
  var softTeals = [
    "rgba(190, 160, 156, ",  // Dusty Rose
    "rgba(176, 80, 80, ",    // Coral Rose Dark
    "rgba(192, 90, 80, ",    // Salmon Dark
    "rgba(192, 74, 74, ",    // Bright Coral Dark
    "rgba(160, 100, 96, ",   // Clay
    "rgba(200, 130, 120, ",  // Soft Salmon
    "rgba(150, 70, 70, ",    // Deep Coral
    "rgba(130, 60, 60, ",    // Ember
    "rgba(170, 90, 84, ",    // Rust Rose
    "rgba(100, 45, 42, ",    // Dark Ember
    "rgba(180, 110, 110, ",  // Muted Rose
  ];

  function randomBrightTeal() {
    return brightTeals[Math.floor(Math.random() * brightTeals.length)];
  }
  function randomSoftTeal() {
    return softTeals[Math.floor(Math.random() * softTeals.length)];
  }

  // Organic shape types
  var SHAPE_ROUND = 0;
  var SHAPE_ELLIPSE = 1;
  var SHAPE_DIAMOND = 2;
  var SHAPE_TEARDROP = 3;
  var SHAPE_AMOEBA = 4;
  var SHAPE_SPIRAL = 5;

  // Respect reduced motion
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    running = false;
  }

  function resize() {
    var rect = container.getBoundingClientRect();
    w = canvas.width = Math.round(rect.width);
    h = canvas.height = Math.round(rect.height);
  }

  function createParticle() {
    var type = Math.random();
    var isActive = type < 0.35;
    var isGentle = type < 0.65;

    // Tail count: 0=none, 1-3 = flagellate tails (more tails = more push)
    var tailRand = Math.random();
    var tailCount = tailRand < 0.50 ? 0 : (tailRand < 0.70 ? 1 : (tailRand < 0.86 ? 2 : 3));
    var tailAngle = tailCount > 0 ? (Math.random() * Math.PI * 2) : 0;

    var baseSpeed, amplitude, freq, size, baseOpacity, colorPrefix;
    var dir;

    if (tailCount > 0) {
      // Tailed: bright teal-cyan range
      dir = 1;
      var speedMult = tailCount === 1 ? 1 : (tailCount === 2 ? 1.6 : 2.4);
      baseSpeed = (0.04 + Math.random() * 0.08) * speedMult;
      amplitude = 0.3 + Math.random() * 0.5;
      freq = 0.00015 + Math.random() * 0.0003;
      size = 1.5 + Math.random() * 2.5;
      baseOpacity = 0.4 + Math.random() * 0.35;
      colorPrefix = randomBrightTeal();
    } else if (isActive) {
      dir = Math.random() > 0.5 ? 1 : -1;
      baseSpeed = 0.02 + Math.random() * 0.05;
      amplitude = 3 + Math.random() * 5;
      freq = 0.0004 + Math.random() * 0.0008;
      size = 2 + Math.random() * 2.5;
      baseOpacity = 0.5 + Math.random() * 0.30;
      colorPrefix = randomSoftTeal();
    } else if (isGentle) {
      dir = Math.random() > 0.5 ? 1 : -1;
      baseSpeed = 0.008 + Math.random() * 0.02;
      amplitude = 1.5 + Math.random() * 3;
      freq = 0.0003 + Math.random() * 0.0006;
      size = 1.2 + Math.random() * 1.5;
      baseOpacity = 0.25 + Math.random() * 0.20;
      colorPrefix = randomSoftTeal();
    } else {
      dir = Math.random() > 0.5 ? 1 : -1;
      baseSpeed = 0.001 + Math.random() * 0.006;
      amplitude = 0.3 + Math.random() * 1.2;
      freq = 0.00015 + Math.random() * 0.0003;
      size = 0.6 + Math.random() * 0.8;
      baseOpacity = 0.15 + Math.random() * 0.15;
      colorPrefix = randomSoftTeal();
    }

    var shapeType = Math.floor(Math.random() * 6); // 6 shapes (0-5)

    return {
      x: Math.random() * Math.max(w, 1),
      y: Math.random() * Math.max(h, 1),
      speed: baseSpeed * dir,
      amplitude: amplitude,
      freq: freq,
      phase: Math.random() * Math.PI * 2,
      wanderPhase: Math.random() * Math.PI * 2,
      wanderFreq: 0.00008 + Math.random() * 0.0002,
      wanderAmount: tailCount > 0 ? (0.001 + Math.random() * 0.004) : (0.003 + Math.random() * 0.012),
      pulseFreq: 0.0002 + Math.random() * 0.0008,
      pulsePhase: Math.random() * Math.PI * 2,
      size: size,
      baseOpacity: baseOpacity,
      colorPrefix: colorPrefix,
      shapeType: shapeType,
      rotation: Math.random() * Math.PI * 2,
      rotSpeed: (Math.random() - 0.5) * 0.0008,
      ellipseStretch: 0.3 + Math.random() * 0.6,
      ellipseAngle: Math.random() * Math.PI,
      tailCount: tailCount,
      tailAngle: tailAngle,
      // Store previous position for trail
      px: 0, py: 0
    };
  }

  function init() {
    particles = [];
    for (var i = 0; i < count; i++) {
      var p = createParticle();
      p.px = p.x;
      p.py = p.y;
      particles.push(p);
    }
  }

  window.addEventListener("resize", function () {
    resize();
    for (var i = 0; i < particles.length; i++) {
      if (particles[i].x > w) particles[i].x = 0;
      if (particles[i].x < 0) particles[i].x = w;
      if (particles[i].y > h) particles[i].y = Math.random() * Math.max(h, 1);
    }
  });

  function draw() {
    if (!booted) {
      requestAnimationFrame(draw);
      return;
    }

    if (!running) {
      // Static frame — not much we can do, just draw once
      return;
    }

    // ---------------------------------------------------------------
    // MOTION TRAIL — semi-transparent overlay instead of clearRect
    // Old particles fade slowly, creating a living glow trail
    // ---------------------------------------------------------------
    frameCount++;
    if (frameCount % 900 === 0) {
      // Full redraw every ~15s to reset accumulated haze
    ctx.fillStyle = "rgba(7, 5, 4, 1)";
    } else {
      // Motion trail — semi-transparent dark overlay
      ctx.fillStyle = "rgba(7, 5, 4, 0.10)";
    }
    ctx.fillRect(0, 0, w, h);

    // ---------------------------------------------------------------
    // DRAW PARTICLES
    // ---------------------------------------------------------------
    var time = Date.now();

    for (var i = 0; i < particles.length; i++) {
      var p = particles[i];

      // Save previous position for trail direction
      p.px = p.x;
      p.py = p.y;

      // Movement: tailed go in tailAngle direction, non-tailed drift horizontally
      var yOff;
      if (p.tailCount > 0) {
        p.x += Math.cos(p.tailAngle) * p.speed;
        p.y += Math.sin(p.tailAngle) * p.speed;
        yOff = Math.sin(time * p.freq + p.phase) * p.amplitude;
      } else {
        var wander = Math.sin(time * p.wanderFreq + p.wanderPhase) * p.wanderAmount;
        p.x += p.speed + wander;
        yOff = Math.sin(time * p.freq + p.phase) * p.amplitude;
      }

      // Slow rotation
      p.rotation += p.rotSpeed;

      // Glow pulse
      var pulse = 0.5 + 0.5 * Math.sin(time * p.pulseFreq + p.pulsePhase);
      pulse = pulse * pulse;

      // Edge fade
      var edgeFade = 1;
      var edgeZone = h * 0.1;
      if (p.y + yOff > h - edgeZone) {
        edgeFade = Math.max(0, (h - (p.y + yOff)) / edgeZone);
      }

      // Recycle off-screen
      if (p.tailCount > 0) {
        // Tailed: recycle on any edge with new random direction
        if (p.x > w + 50 || p.x < -50 || p.y > h + 50 || p.y < -50) {
          p.x = 10 + Math.random() * Math.max(w - 20, 1);
          p.y = 10 + Math.random() * Math.max(h - 20, 1);
          p.tailAngle = Math.random() * Math.PI * 2;
          p.phase = Math.random() * Math.PI * 2;
        }
      } else {
        if (p.x > w + 30) {
          p.x = -10;
          p.y = Math.random() * Math.max(h, 1);
          p.phase = Math.random() * Math.PI * 2;
        } else if (p.x < -30) {
          p.x = w + 10;
          p.y = Math.random() * Math.max(h, 1);
          p.phase = Math.random() * Math.PI * 2;
        }
      }

      var drawY = p.y + yOff;
      var finalOpacity = p.baseOpacity * pulse * edgeFade;

      if (finalOpacity < 0.02) continue;

      // Breathe-pulse: core size oscillates with glow rhythm
      var breathSize = p.size * (0.85 + 0.15 * pulse);

      var color = p.colorPrefix;

      // --- GLOW (large soft halo behind particle) ---
      var glowRadius = Math.max(p.size * 6, 15);
      ctx.save();
      var grad = ctx.createRadialGradient(p.x, drawY, 0, p.x, drawY, glowRadius);
      grad.addColorStop(0, color + (finalOpacity * 0.7) + ")");
      grad.addColorStop(0.3, color + (finalOpacity * 0.15) + ")");
      grad.addColorStop(1, color + "0)");
      ctx.fillStyle = grad;
      ctx.beginPath();
      ctx.arc(p.x, drawY, glowRadius, 0, Math.PI * 2);
      ctx.fill();
      ctx.restore();

      // --- FLAGELLATE TAILS (1-3 undulating flagella trailing behind) ---
      if (p.tailCount > 0) {
        var trailAngle = p.tailAngle + Math.PI; // opposite to movement
        var perpAngle = trailAngle + Math.PI / 2; // perpendicular for spread + wave
        var tailLen = p.size * 2 + p.speed * 50;
        var tailSegs = 10;
        var tailOpacity = p.tailCount === 1 ? 0.30 : (p.tailCount === 2 ? 0.25 : 0.20);
        var tailWidth = p.tailCount === 1 ? 0.25 : (p.tailCount === 2 ? 0.20 : 0.15);

        for (var ti = 0; ti < p.tailCount; ti++) {
          // Spread angle so tails fan out perpendicular to trail
          var spread;
          if (p.tailCount === 1) spread = 0;
          else if (p.tailCount === 2) spread = ti === 0 ? -0.22 : 0.22;
          else spread = ti === 0 ? -0.32 : (ti === 1 ? 0 : 0.32);

          // Each tail has independent wave phase
          var wavePhase = p.phase + ti * 1.3;

          ctx.save();
          ctx.beginPath();
          ctx.moveTo(p.x, drawY);
          for (var j = 1; j <= tailSegs; j++) {
            var t = j / tailSegs;
            // Base trail behind (opposite to movement)
            var bx = p.x + Math.cos(trailAngle) * tailLen * t;
            var by = drawY + Math.sin(trailAngle) * tailLen * t;
            // Spread fan (perpendicular to trail)
            bx += Math.cos(perpAngle) * spread * tailLen * t;
            by += Math.sin(perpAngle) * spread * tailLen * t;
            // Wave undulation (perpendicular to trail)
            var wave = Math.sin(time * 0.003 + j * 0.9 + wavePhase) * p.size * 0.35 * t;
            bx += Math.cos(perpAngle) * wave;
            by += Math.sin(perpAngle) * wave;
            ctx.lineTo(bx, by);
          }
          ctx.strokeStyle = color + (finalOpacity * tailOpacity) + ")";
          ctx.lineWidth = Math.max(p.size * tailWidth, 0.3);
          ctx.lineCap = "round";
          ctx.stroke();
          ctx.restore();
        }
      }

      // --- CORE (the particle shape itself) ---
      ctx.save();
      ctx.translate(p.x, drawY);
      ctx.rotate(p.rotation);
      ctx.fillStyle = color + finalOpacity + ")";

      switch (p.shapeType) {
        case SHAPE_ROUND:
          ctx.beginPath();
          for (var j = 0; j < 10; j++) {
            var a = (j / 10) * Math.PI * 2;
            var wobble = 1 + Math.sin(j * 2.7) * 0.06 + Math.sin(j * 5.3) * 0.04;
            var r = breathSize * wobble;
            if (j === 0) ctx.moveTo(Math.cos(a) * r, Math.sin(a) * r);
            else ctx.lineTo(Math.cos(a) * r, Math.sin(a) * r);
          }
          ctx.closePath();
          break;

        case SHAPE_ELLIPSE:
          ctx.beginPath();
          ctx.ellipse(0, 0, breathSize * (1 + p.ellipseStretch * 0.6), breathSize, p.ellipseAngle, 0, Math.PI * 2);
          break;

        case SHAPE_DIAMOND:
          ctx.beginPath();
          ctx.moveTo(0, -breathSize * 1.15);
          ctx.lineTo(breathSize * 0.9, 0);
          ctx.lineTo(0, breathSize * 1.15);
          ctx.lineTo(-breathSize * 0.9, 0);
          ctx.closePath();
          break;

        case SHAPE_TEARDROP:
          ctx.beginPath();
          ctx.moveTo(0, -breathSize * 1.2);
          ctx.quadraticCurveTo(breathSize * 1.2, -breathSize * 0.1, breathSize * 0.5, breathSize * 0.8);
          ctx.quadraticCurveTo(0, breathSize * 1.35, -breathSize * 0.5, breathSize * 0.8);
          ctx.quadraticCurveTo(-breathSize * 1.2, -breathSize * 0.1, 0, -breathSize * 1.2);
          ctx.closePath();
          break;

        case SHAPE_AMOEBA:
          ctx.beginPath();
          var np = 16;
          for (var j = 0; j < np; j++) {
            var a = (j / np) * Math.PI * 2;
            var lobe1 = Math.sin(a * 2 + time * 0.001 + p.phase) * 0.2;
            var lobe2 = Math.sin(a * 3 + time * 0.0007 + p.phase * 1.3) * 0.15;
            var lobe3 = Math.sin(a * 5 + time * 0.0005 + p.phase * 0.7) * 0.1;
            var r = breathSize * (1 + lobe1 + lobe2 + lobe3);
            if (j === 0) ctx.moveTo(Math.cos(a) * r, Math.sin(a) * r);
            else ctx.lineTo(Math.cos(a) * r, Math.sin(a) * r);
          }
          ctx.closePath();
          break;

        case SHAPE_SPIRAL:
          ctx.beginPath();
          var sp = 28;
          for (var j = 0; j < sp; j++) {
            var a = (j / sp) * Math.PI * 2;
            // Spiral arm: single dominant bulge sweeps around like a diatom shell
            var arm = 0.7 + 0.5 * (0.5 + 0.5 * Math.sin(a + 0.4 * Math.sin(a + time * 0.0005 + p.phase)));
            var r = breathSize * arm;
            if (j === 0) ctx.moveTo(Math.cos(a) * r, Math.sin(a) * r);
            else ctx.lineTo(Math.cos(a) * r, Math.sin(a) * r);
          }
          ctx.closePath();
          break;
      }

      ctx.fill();
      ctx.restore();
    }

    requestAnimationFrame(draw);
  }

  function boot() {
    resize();
    if (w === 0 || h === 0) {
      requestAnimationFrame(boot);
      return;
    }
    booted = true;
    init();
    // First frame: draw initial background so trail overlay has something to fade from
    ctx.fillStyle = "rgba(3, 6, 13, 1)";
    ctx.fillRect(0, 0, w, h);
    draw();
  }

  requestAnimationFrame(boot);
})();

// Modello 3D (disegnato a mano su canvas 2D) del setup di Dario:
// Montatura (Sky-Watcher, Celestron, ZWO AM3/AM5) + tubo (rifrattore, Newton, Schmidt-Cassegrain) + ASI585MC Air.
// Scelte dalle impostazioni: o.montatura = 'skywatcher'|'celestron'|'zwo', o.tubo = 'rifrattore'|'newton'|'sct'.
// Usato sia dal monitor (ui/index.html) sia dal report (incorporato nel file HTML).
// Sistema di riferimento: x = est, y = nord, z = alto. Unita' ~ 1 = 50 cm.
(function (glob) {
  const V = {
    add: (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]], sub: (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]],
    mul: (a, s) => [a[0] * s, a[1] * s, a[2] * s], dot: (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2],
    cross: (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]],
    norm: a => { const l = Math.hypot(...a) || 1; return [a[0] / l, a[1] / l, a[2] / l]; }
  };
  const C = {   // colori (RGB)
    nero: [34, 36, 42], neroOpaco: [46, 49, 56], grafite: [70, 74, 84], acciaio: [176, 182, 192], cromo: [214, 218, 226],
    bianco: [236, 237, 240], biancoAvorio: [226, 224, 216], rosso: [196, 38, 46], rossoScuro: [140, 24, 30],
    oro: [196, 160, 92], vetro: [24, 40, 70], azzurro: [70, 120, 190], verde: [40, 170, 80], arancio: [214, 110, 40],
    rame: [190, 105, 55], acciaioScuro: [120, 126, 136]
  };

  let cacheChiave = null, cachePolys = null;
  function disegna(ctx, w, h, o) {
    // o: {alt, az, pier:'West'|'East', lat (gradi), view:{yaw,pitch}, rosso:bool, freccia:'testo', colori:{linea,testo,acc,nord}}
    const lat = o.lat * Math.PI / 180, a = o.alt * Math.PI / 180, A = o.az * Math.PI / 180;
    const t = [Math.cos(a) * Math.sin(A), Math.cos(a) * Math.cos(A), Math.sin(a)];   // direzione del tubo
    const p = [0, Math.cos(lat), Math.sin(lat)];                                      // asse polare
    let d = V.norm(V.cross(p, t));                                                    // asse DEC (verso il tubo)
    if ((o.pier === 'West' && d[0] > 0) || (o.pier === 'East' && d[0] < 0)) d = V.mul(d, -1);
    const e = V.norm(V.cross(t, d));                                                  // "sopra" il tubo (lato maniglia)
    const vw = o.view || {yaw: -0.65, pitch: 0.32};
    const cy = Math.cos(vw.yaw), sy = Math.sin(vw.yaw), cp = Math.cos(vw.pitch), sp = Math.sin(vw.pitch);
    const sc = Math.min(w, h) * .255, ox = w / 2, oy = h * .47;
    const P = v => { const X1 = v[0] * cy - v[1] * sy, Y1 = v[0] * sy + v[1] * cy;
      return [ox + X1 * sc, oy - (v[2] * cp + Y1 * sp) * sc, Y1 * cp - v[2] * sp]; };
    const chiave = [o.alt.toFixed(2), o.az.toFixed(2), o.pier, o.lat, o.montatura, o.tubo].join();
    const nuova = chiave !== cacheChiave;
    const polys = nuova ? [] : cachePolys, luce = V.norm([-.4, -.55, .75]);

    let strato = 0;   // >0: pezzo montato sopra un altro (anello, fascia, bordo): va disegnato dopo
    const cylS = (...a) => { strato = 1; cyl(...a); strato = 0; };
    const cylD = (...a) => { strato = 2; cyl(...a); strato = 0; };   // dischi sul fronte (vetro, bocca, secondario)
    function cyl(c0, c1, r, col, n = 20, r1) {
      if (!nuova) return;
      r1 = r1 == null ? r : r1;
      n = Math.max(6, Math.round(n * (r > .1 ? .6 : .45)));          // leggero: meno facce
      const ax = V.norm(V.sub(c1, c0)); const u = V.norm(V.cross(ax, Math.abs(ax[2]) < .9 ? [0, 0, 1] : [1, 0, 0])); const v = V.cross(ax, u);
      const ring = (c, rr) => [...Array(n)].map((_, i) => { const q = i / n * Math.PI * 2; return V.add(c, V.add(V.mul(u, Math.cos(q) * rr), V.mul(v, Math.sin(q) * rr))); });
      // a pezzi lungo l'asse e coperchi a spicchi: l'ordinamento per profondita' resta corretto
      const L = Math.hypot(...V.sub(c1, c0)), nk = Math.max(1, Math.ceil(L / .1));
      const anelli = [...Array(nk + 1)].map((_, k) => ring(V.add(c0, V.mul(V.sub(c1, c0), k / nk)), r + (r1 - r) * k / nk));
      for (let k = 0; k < nk; k++) { const a0 = anelli[k], a1 = anelli[k + 1], cc = V.add(c0, V.mul(V.sub(c1, c0), (k + .5) / nk));
        for (let i = 0; i < n; i++) { const j = (i + 1) % n;
          polys.push({b: strato, pts: [a0[i], a0[j], a1[j], a1[i]], n: V.norm(V.sub(V.mul(V.add(a0[i], a0[j]), .5), V.add(c0, V.mul(V.sub(c1, c0), k / nk)))), col}); } }
      const tappo = (c, rr, nn, bb) => { for (let i = 0; i < n; i++) { const j = (i + 1) % n; polys.push({b: bb, pts: [c, rr[i], rr[j]], n: nn, col}); } };
      tappo(c0, anelli[0], V.mul(ax, -1), 0); tappo(c1, anelli[nk], ax, strato >= 2 ? strato : 0);   // solo il disco davanti va sopra
    }
    // scatola orientata: centro c, assi u v k (unitari), semi-dimensioni su,sv,sk
    function box(c, u, v, k, su, sv, sk, col) {
      if (!nuova) return;
      const q = (i, j, l) => V.add(c, V.add(V.mul(u, i * su), V.add(V.mul(v, j * sv), V.mul(k, l * sk))));
      const F = [[[1, -1, -1], [1, 1, -1], [1, 1, 1], [1, -1, 1], u], [[-1, -1, -1], [-1, -1, 1], [-1, 1, 1], [-1, 1, -1], V.mul(u, -1)],
        [[-1, 1, -1], [-1, 1, 1], [1, 1, 1], [1, 1, -1], v], [[-1, -1, -1], [1, -1, -1], [1, -1, 1], [-1, -1, 1], V.mul(v, -1)],
        [[-1, -1, 1], [1, -1, 1], [1, 1, 1], [-1, 1, 1], k], [[-1, -1, -1], [-1, 1, -1], [1, 1, -1], [1, -1, -1], V.mul(k, -1)]];
      for (const f of F) polys.push({b: strato, pts: f.slice(0, 4).map(z => q(...z)), n: f[4], col});
    }
    const X = [1, 0, 0], Y = [0, 1, 0], Z = [0, 0, 1];

    // ---------------- palette per famiglia di montatura
    const MONT = o.montatura || 'skywatcher', TUBO = o.tubo || 'rifrattore';
    const PAL = {
      // Sky-Watcher HEQ5 / EQ6: bianca con cerchi verdi, treppiede in acciaio
      skywatcher: {legUp: C.acciaioScuro, leg: C.acciaio, clamp: C.bianco, testa: C.bianco, corpo: C.bianco, cerchio: C.verde,
                   coperchio: C.biancoAvorio, logo: C.nero, barra: C.cromo, peso: C.bianco, pomello: C.nero, cw: 2, polare: true},
      // Celestron AVX / CGEM: corpo grafite, dettagli argento, treppiede in acciaio
      celestron: {legUp: C.acciaio, leg: C.cromo, clamp: C.nero, testa: C.neroOpaco, corpo: C.neroOpaco, cerchio: C.acciaio,
                  coperchio: C.grafite, logo: C.acciaio, barra: C.cromo, peso: C.acciaio, pomello: C.acciaio, cw: 2, polare: true},
      // ZWO AM3 / AM5: testa armonica rossa compatta, treppiede in carbonio, senza contrappesi
      zwo: {legUp: C.nero, leg: C.neroOpaco, clamp: C.rosso, testa: C.nero, corpo: C.rosso, cerchio: C.nero,
            coperchio: C.rossoScuro, logo: C.nero, barra: C.acciaio, peso: C.acciaio, pomello: C.nero, cw: 0, polare: false}
    }[MONT] || null;
    const K = PAL || {};

    // ---------------- treppiede
    const testaT = [0, 0, -0.66];
    for (let k = 0; k < 3; k++) {
      const q = k * 2 * Math.PI / 3 + Math.PI / 2, dir = [Math.cos(q), Math.sin(q), 0];
      const piede = [dir[0] * .85, dir[1] * .85, -1.7], att = [dir[0] * .17, dir[1] * .17, -0.74];
      const mezzo = V.add(V.mul(att, .45), V.mul(piede, .55));
      const rg = MONT === 'zwo' ? .036 : .04;
      cyl(att, mezzo, rg, K.legUp, 12);
      cyl(mezzo, V.add(mezzo, V.mul(V.norm(V.sub(piede, att)), .06)), rg + .006, K.clamp, 12);
      cyl(mezzo, piede, MONT === 'zwo' ? .03 : .031, K.leg, 12);
      cyl(V.sub(piede, V.mul(V.norm(V.sub(piede, att)), .1)), piede, .04, MONT === 'celestron' ? C.nero : K.clamp, 12);
      cyl(att, V.add(att, [0, 0, .08]), .06, K.testa, 12);
      if (MONT !== 'zwo') cyl([dir[0] * .08, dir[1] * .08, -1.06], V.add(V.mul(att, .6), V.mul(piede, .4)), .014, MONT === 'celestron' ? C.acciaio : C.bianco, 6);
    }
    if (MONT !== 'zwo') {
      cyl([0, 0, -1.08], [0, 0, -1.05], .2, MONT === 'celestron' ? C.neroOpaco : C.bianco, 30);
      for (let k = 0; k < 6; k++) { const q = k * Math.PI / 3; cyl([Math.cos(q) * .13, Math.sin(q) * .13, -1.048], [Math.cos(q) * .13, Math.sin(q) * .13, -1.046], .035, C.nero, 10); }
      cyl([0, 0, -1.05], [0, 0, -.8], .025, C.acciaio, 8);
    }
    cyl([0, 0, -0.8], testaT, .2, K.testa, 30);

    let sella;
    if (MONT === 'zwo') {
      // ---------------- AM3/AM5: base piatta, corpo AR rosso compatto, testa DEC rossa
      cyl(testaT, [0, 0, -0.6], .16, C.nero, 28);
      box([0, -.02, -.5], X, Y, Z, .12, .11, .08, C.rosso);                                     // supporto latitudine
      cyl([.12, -.02, -.5], [.125, -.02, -.5], .06, C.nero, 20);
      cyl([-.12, -.02, -.5], [-.125, -.02, -.5], .06, C.nero, 20);
      const ar0 = V.add([0, -.03, -.42], V.mul(p, -.2)), ar1 = V.add([0, -.03, -.42], V.mul(p, .2));
      cyl(ar0, ar1, .14, C.rosso, 30);                                                           // riduttore armonico AR
      cylS(ar0, V.add(ar0, V.mul(p, .03)), .142, C.nero, 30);
      cylS(V.sub(ar1, V.mul(p, .03)), ar1, .142, C.nero, 30);
      const ex = V.norm(V.cross(p, X));
      box(V.add(V.add(ar0, V.mul(p, .2)), V.mul(ex, -.13)), p, ex, X, .13, .05, .1, C.nero);    // elettronica
      const centro = V.add(ar1, V.mul(p, .1));
      cyl(V.sub(centro, V.mul(d, .14)), V.add(centro, V.mul(d, .16)), .12, C.rosso, 28);         // asse DEC armonico
      cylS(V.sub(centro, V.mul(d, .14)), V.sub(centro, V.mul(d, .12)), .122, C.nero, 28);
      sella = V.add(centro, V.mul(d, .2));
      box(sella, t, e, d, .12, .065, .04, C.nero);
      cyl(V.add(sella, V.mul(e, .065)), V.add(sella, V.mul(e, .12)), .03, C.rosso, 12);         // pomello sella
    } else {
      // ---------------- equatoriale tedesca classica (Sky-Watcher / Celestron)
      cyl(testaT, [0, 0, -0.56], .15, K.corpo, 28);
      cylS([0, 0, -0.56], [0, 0, -0.535], .152, K.cerchio, 28);
      box([0, -.02, -.44], X, Y, Z, .13, .1, .09, K.corpo);
      cyl([.13, -.02, -.44], [.14, -.02, -.44], .075, K.logo, 22);
      cyl([-.13, -.02, -.44], [-.14, -.02, -.44], .075, K.logo, 22);
      cyl([0, -.12, -.5], [0, -.32, -.47], .016, C.acciaio, 8);
      cyl([0, -.32, -.47], [0, -.36, -.47], .035, C.nero, 10);
      cyl([.1, .05, -.5], [.26, .05, -.5], .014, C.acciaio, 8);
      const ar0 = V.add([0, -.03, -.38], V.mul(p, -.36)), ar1 = V.add([0, -.03, -.38], V.mul(p, .22));
      cyl(ar0, ar1, .15, K.corpo, 30);
      cylS(V.add(ar0, V.mul(p, .02)), V.add(ar0, V.mul(p, .06)), .152, K.cerchio, 30);
      if (K.polare) cyl(ar0, V.sub(ar0, V.mul(p, .08)), .06, C.nero, 18);
      const ex = V.norm(V.cross(p, X));
      box(V.add(V.add(ar0, V.mul(p, .25)), V.mul(ex, -.16)), p, ex, X, .17, .06, .14, K.corpo);
      box(V.add(V.add(ar0, V.mul(p, .25)), V.mul(ex, -.225)), p, ex, X, .12, .006, .1, K.coperchio);
      const centro = V.add(ar1, V.mul(p, .1));
      cyl(V.sub(centro, V.mul(d, .24)), V.add(centro, V.mul(d, .18)), .13, K.corpo, 28);
      cylS(V.sub(centro, V.mul(d, .2)), V.sub(centro, V.mul(d, .16)), .132, K.cerchio, 28);
      const lp = V.norm(V.cross(d, p));
      box(V.add(centro, V.mul(lp, .14)), d, lp, p, .12, .05, .1, K.corpo);
      cyl(V.sub(centro, V.mul(d, .24)), V.sub(centro, V.mul(d, 1.2)), .026, K.barra, 14);
      for (const z0 of [.72, .9].slice(0, K.cw)) cyl(V.sub(centro, V.mul(d, z0)), V.sub(centro, V.mul(d, z0 + .13)), .13, K.peso, 28);
      for (const z0 of [.785, .965].slice(0, K.cw)) {
        const c0 = V.sub(centro, V.mul(d, z0));
        cyl(V.add(c0, V.mul(lp, .12)), V.add(c0, V.mul(lp, .2)), .008, C.acciaio, 6);
        cyl(V.add(c0, V.mul(lp, .2)), V.add(c0, V.mul(lp, .21)), .02, C.acciaio, 8);
      }
      cyl(V.sub(centro, V.mul(d, 1.2)), V.sub(centro, V.mul(d, 1.24)), .045, C.nero, 14);
      sella = V.add(centro, V.mul(d, .24));
      box(sella, t, e, d, .14, .07, .05, K.corpo);
      for (const sg of [-.06, .06]) {
        cyl(V.add(V.add(sella, V.mul(t, sg)), V.mul(e, .07)), V.add(V.add(sella, V.mul(t, sg)), V.mul(e, .13)), .014, C.acciaio, 8);
        cyl(V.add(V.add(sella, V.mul(t, sg)), V.mul(e, .13)), V.add(V.add(sella, V.mul(t, sg)), V.mul(e, .18)), .04, K.pomello, 12);
      }
    }

    // ---------------- camera di ripresa (ASI585MC Air): cilindro rosso con retro nero
    function camera(T0, ax) {
      const Q = s => V.add(T0, V.mul(ax, s));
      cyl(Q(0), Q(.02), .075, C.nero, 30);
      cyl(Q(.02), Q(.14), .08, C.rosso, 30);
      cyl(Q(.14), Q(.16), .078, C.nero, 30);
      for (let i = 0; i < 3; i++) cylS(Q(.05 + i * .035), Q(.055 + i * .035), .082, C.rossoScuro, 30);
    }
    const anelli = (T, R, pos, colA) => { strato = 1; for (const s2 of pos) {
      cyl(T(s2 - .025), T(s2 + .025), R * 1.06, colA, 32);
      box(V.add(T(s2), V.mul(d, -R - .02)), t, e, d, .03, .03, .03, colA);
      box(V.add(T(s2), V.mul(d, R + .02)), t, e, d, .03, .03, .03, colA);
    } strato = 0; };

    let T, fronte, punta;
    if (TUBO === 'newton') {
      // ---------------- Newton Sky-Watcher (Explorer / Quattro): tubo nero, focheggiatore laterale vicino all'apertura
      const R = .17, asse = V.add(sella, V.mul(d, R + .1));
      T = s => V.add(asse, V.mul(t, s));
      box(V.add(T(-.05), V.mul(d, -R - .045)), t, e, d, .32, .05, .022, C.nero);                // barra a coda di rondine
      cyl(T(-.5), T(.62), R, C.nero, 34);                                                        // tubo
      cylS(T(-.5), T(-.44), R * 1.02, C.acciaio, 34);                                             // cella primario
      cyl(T(-.52), T(-.5), R * .9, C.nero, 34);
      cylS(T(.56), T(.62), R * 1.02, C.acciaio, 34);                                              // anello anteriore
      cylD(T(.618), T(.62), R * .96, [10, 12, 18], 34);                                           // bocca aperta (buio)
      cylD(T(.615), T(.62), .035, C.grafite, 12);                                                 // secondario
      anelli(T, R, [-.3, .3], C.acciaio);
      const fz = V.add(T(.38), V.mul(e, R));                                                     // focheggiatore laterale
      cyl(fz, V.add(fz, V.mul(e, .1)), .06, C.acciaio, 20);
      cyl(V.add(fz, V.mul(e, .1)), V.add(fz, V.mul(e, .14)), .05, C.nero, 20);
      for (const sg of [1, -1]) cyl(V.add(fz, V.add(V.mul(e, .06), V.mul(t, .07 * sg))), V.add(fz, V.add(V.mul(e, .06), V.mul(t, .11 * sg))), .03, C.nero, 12);
      camera(V.add(fz, V.mul(e, .14)), e);
      cyl(V.add(T(-.05), V.mul(e, R)), V.add(T(.15), V.mul(e, R)), .03, C.nero, 10);             // cercatore
      fronte = T(.62); punta = T(.4);
    } else if (TUBO === 'sct') {
      // ---------------- Schmidt-Cassegrain (Celestron C8): tubo corto e largo, lastra correttrice, camera dietro
      const R = .16, asse = V.add(sella, V.mul(d, R + .1));
      T = s => V.add(asse, V.mul(t, s));
      box(V.add(T(-.02), V.mul(d, -R - .045)), t, e, d, .26, .05, .022, C.nero);
      cyl(T(-.26), T(.3), R, C.arancio, 34);                                                     // tubo
      cylS(T(.3), T(.36), R * 1.03, C.nero, 34);                                                  // ghiera anteriore
      cylD(T(.355), T(.36), R * .93, C.vetro, 34);                                                // lastra correttrice
      cylD(T(.358), T(.362), .055, C.nero, 16);                                                   // ostruzione secondario
      cylS(T(-.32), T(-.26), R * 1.02, C.neroOpaco, 34);                                          // cella posteriore
      for (const sg of [1, -1]) cyl(V.add(T(-.25), V.mul(d, R * sg * .9)), V.add(T(-.18), V.mul(d, R * sg * .9)), .025, C.nero, 10);
      cyl(V.add(T(-.18), V.mul(e, R)), V.add(T(.02), V.mul(e, R)), .028, C.nero, 10);            // cercatore
      cyl(T(-.32), T(-.4), .05, C.nero, 18);                                                     // visual back
      cyl(T(-.4), T(-.46), .07, C.nero, 22);                                                     // OAG
      camera(T(-.46), V.mul(t, -1));
      fronte = T(.36); punta = T(.2);
    } else if (TUBO === 'piccolo') {
      // ---------------- rifrattore piccolo (tipo Askar 50P / FMA): tubo corto e sottile, anello unico
      const R = .055, asse = V.add(sella, V.mul(d, .14));
      T = s => V.add(asse, V.mul(t, s));
      box(V.add(T(-.02), V.mul(d, -R - .05)), t, e, d, .13, .04, .02, C.nero);                  // piastrina
      cyl(T(-.18), T(.3), R, C.bianco, 26);
      cylS(T(.04), T(.06), R * 1.04, C.arancio, 26);
      cylS(T(.3), T(.34), R * 1.06, C.nero, 26);
      cylD(T(.338), T(.34), R * .9, C.vetro, 26);
      cylS(T(-.06), T(.02), R * 1.18, C.nero, 26);                                                // anello a morsetto
      box(V.add(T(-.02), V.mul(d, -R - .025)), t, e, d, .04, .025, .03, C.nero);
      cyl(T(-.18), T(-.26), .045, C.nero, 20);                                                   // focheggiatore elicoidale
      cylS(T(-.2), T(-.23), .052, C.rame, 20);
      cyl(T(-.26), T(-.3), .06, C.nero, 22);
      camera(T(-.3), V.mul(t, -1));
      fronte = T(.34); punta = T(.25);
    } else if (TUBO === 'rc') {
      // ---------------- Ritchey-Chretien (tipo GSO RC 8"): tubo bianco, celle nere, bocca aperta con lo spider
      const R = .17, asse = V.add(sella, V.mul(d, R + .1));
      T = s => V.add(asse, V.mul(t, s));
      box(V.add(T(-.02), V.mul(d, -R - .045)), t, e, d, .3, .05, .022, C.nero);
      box(V.add(T(-.02), V.mul(d, R + .045)), t, e, d, .26, .035, .018, C.nero);
      cyl(T(-.3), T(.42), R, C.bianco, 34);
      cylS(T(-.36), T(-.3), R * 1.03, C.nero, 34);                                                // cella primario
      cylS(T(.42), T(.48), R * 1.03, C.nero, 34);                                                 // anello anteriore
      cylD(T(.476), T(.48), R * .96, [10, 12, 18], 34);                                           // bocca aperta
      cylD(T(.47), T(.482), .075, C.nero, 18);                                                    // supporto secondario
      for (let k = 0; k < 4; k++) { const q = k * Math.PI / 2 + .3, w = V.add(V.mul(e, Math.cos(q)), V.mul(d, Math.sin(q)));
        strato = 3; box(V.add(T(.481), V.mul(w, .12)), w, V.norm(V.cross(t, w)), t, .05, .003, .003, C.grafite); strato = 0; }   // razze dello spider
      anelli(T, R, [-.18, .26], C.nero);
      cyl(T(-.36), T(-.44), .07, C.nero, 22);                                                    // focheggiatore
      for (const sg of [1, -1]) cyl(V.add(T(-.4), V.mul(e, .07 * sg)), V.add(T(-.4), V.mul(e, .11 * sg)), .03, C.nero, 12);
      cyl(T(-.44), T(-.5), .075, C.nero, 22);
      camera(T(-.5), V.mul(t, -1));
      fronte = T(.48); punta = T(.3);
    } else {
      // ---------------- rifrattore apocromatico (Askar 103APO): bianco con fascia arancio
      const R = .12, asse = V.add(sella, V.mul(d, .23));
      T = s => V.add(asse, V.mul(t, s));
      box(V.add(T(-.04), V.mul(d, -R - .045)), t, e, d, .3, .05, .022, C.arancio);
      box(V.add(T(-.04), V.mul(d, R + .045)), t, e, d, .26, .035, .018, C.arancio);
      cyl(T(-.36), T(.82), R, C.bianco, 32);
      cylS(T(.1), T(.135), R * 1.03, C.arancio, 32);
      cylS(T(.82), T(.86), R * 1.02, C.nero, 32);
      cylD(T(.855), T(.86), R * .9, C.vetro, 32);
      anelli(T, R, [-.24, .02], C.nero);
      for (const s2 of [-.24, .02]) cyl(V.add(T(s2), V.mul(e, R * 1.08)), V.add(T(s2), V.mul(e, R * 1.08 + .07)), .018, C.arancio, 8);
      cyl(T(-.36), T(-.4), R * .98, C.bianco, 30);
      cyl(T(-.4), T(-.42), R * .9, C.nero, 30);
      cyl(T(-.42), T(-.56), .085, C.nero, 24);
      box(V.add(T(-.49), V.mul(d, -.09)), t, e, d, .05, .055, .035, C.nero);
      for (const sg of [1, -1]) cyl(V.add(T(-.49), V.add(V.mul(d, -.1), V.mul(e, .055 * sg))), V.add(T(-.49), V.add(V.mul(d, -.1), V.mul(e, .1 * sg))), .04, C.rame, 16);
      cyl(V.add(T(-.47), V.mul(d, .085)), V.add(T(-.47), V.mul(d, .12)), .02, C.acciaio, 10);
      cyl(T(-.56), T(-.6), .095, C.rame, 30);
      cyl(T(-.6), T(-.67), .07, C.nero, 24);
      box(V.add(T(-.635), V.mul(e, -.08)), t, e, d, .03, .04, .03, C.nero);
      camera(T(-.67), V.mul(t, -1));
      fronte = T(.86); punta = T(.7);
    }

    // ---------------- orizzonte, punti cardinali, raggio verso l'oggetto
    const col = o.colori || {};
    ctx.strokeStyle = col.linea || '#2a3346'; ctx.lineWidth = 1; ctx.beginPath();
    for (let i = 0; i <= 72; i++) { const q = i / 72 * Math.PI * 2, s = P([Math.sin(q) * 1.9, Math.cos(q) * 1.9, -1.7]); i ? ctx.lineTo(s[0], s[1]) : ctx.moveTo(s[0], s[1]); }
    ctx.stroke(); ctx.font = '600 12px Segoe UI, system-ui'; ctx.textAlign = 'center';
    for (const [nm, q] of [['N', 0], ['E', 90], ['S', 180], [o.ovest || 'O', 270]]) { const r = q * Math.PI / 180, s = P([Math.sin(r) * 2.15, Math.cos(r) * 2.15, -1.7]);
      ctx.fillStyle = nm === 'N' ? (col.nord || '#ff4f8b') : (col.testo || '#647089'); ctx.fillText(nm, s[0], s[1] + 4); }
    const s0 = P(fronte), s1 = P(V.add(fronte, V.mul(t, 1.7)));
    const g = ctx.createLinearGradient(s0[0], s0[1], s1[0], s1[1]); g.addColorStop(0, (col.acc || '#8b7bff') + '88'); g.addColorStop(1, (col.acc || '#8b7bff') + '00');
    ctx.strokeStyle = g; ctx.lineWidth = 2; ctx.setLineDash([4, 5]); ctx.beginPath(); ctx.moveTo(s0[0], s0[1]); ctx.lineTo(s1[0], s1[1]); ctx.stroke(); ctx.setLineDash([]);

    if (nuova) { cacheChiave = chiave; cachePolys = polys; }
    // ---------------- pittura (dal fondo verso chi guarda)
    const vista = V.norm([-(sy * cp), -(cy * cp), sp]), mezzo = V.norm(V.add(luce, vista));
    const pr = [];
    for (const q of polys) {
      if (V.dot(q.n, vista) < -0.02) continue;                        // faccia girata: non si vede
      const pts = q.pts.map(P); let z = 0; for (const y of pts) z += y[2];
      pr.push({q, s: pts, z: z / pts.length - (q.b || 0) * .09});
    }
    pr.sort((x, y) => y.z - x.z);
    for (const {q, s: qs} of pr) {
      const dif = Math.max(0, V.dot(q.n, luce));
      const rif = q.col === C.vetro ? 0 : Math.pow(Math.max(0, V.dot(mezzo, q.n)), 18) * 60;  // riflesso
      const k = .62 + .45 * dif;
      let [r, gg, b] = q.col.map(c => Math.min(255, c * k + rif));
      if (o.rosso) { const l = (r + gg + b) / 3; r = l * 1.1; gg = l * .18; b = l * .15; }
      ctx.fillStyle = `rgb(${r | 0},${gg | 0},${b | 0})`; ctx.strokeStyle = ctx.fillStyle; ctx.lineWidth = .6;
      ctx.beginPath(); qs.forEach((s, i) => i ? ctx.lineTo(s[0], s[1]) : ctx.moveTo(s[0], s[1])); ctx.closePath(); ctx.fill(); ctx.stroke();
    }
    if (o.freccia) {
      const c = P(punta); ctx.font = '700 13px Segoe UI, system-ui'; ctx.fillStyle = col.testoForte || '#e7ecf5'; ctx.fillText(o.freccia, c[0], c[1] - 22);
    }
  }
  glob.Montatura3D = {disegna, V};
})(typeof window !== 'undefined' ? window : globalThis);

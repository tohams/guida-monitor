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

  // East, north, up. At a celestial pole the tube and RA axis are parallel,
  // so their cross product cannot determine roll. Use the home pose there.
  function mountAxes(o) {
    const lat = o.lat * Math.PI / 180, a = o.alt * Math.PI / 180, A = o.az * Math.PI / 180;
    const p = [0, Math.cos(lat), Math.sin(lat)];
    let t = [Math.cos(a) * Math.sin(A), Math.cos(a) * Math.cos(A), Math.sin(a)];
    const cross = V.cross(p, t);
    const polar = Math.hypot(...cross) < Math.sin(.001 * Math.PI / 180);
    let d;
    if (polar) {
      t = V.mul(p, V.dot(p, t) < 0 ? -1 : 1);
      d = [0, -Math.sin(lat), Math.cos(lat)];
    } else {
      d = V.norm(cross);
      if ((o.pier === 'West' && d[0] > 0) || (o.pier === 'East' && d[0] < 0)) d = V.mul(d, -1);
      const f = o.flipProgress;
      if (f === 1) {
        d = V.mul(d, -1);
      } else if (f > 0 && f < 1) {
        // Rotate the two joints, not the pointing vector. At home the saddle
        // is above the polar axis and the tube points at the visible pole.
        const home = [0, -Math.sin(lat), Math.cos(lat)];
        const pole = lat < 0 ? V.mul(p, -1) : p;
        const ra0 = Math.atan2(d[0], V.dot(d, home));
        const ra1 = ra0 + (ra0 < 0 ? Math.PI : -Math.PI);
        const dec0 = Math.atan2(V.dot(t, V.cross(d, pole)), V.dot(t, pole));

        // Two cubic arcs meet at RA zero with the same angular velocity,
        // including for a flip slightly before or after the meridian.
        const phase = 2*f - 1, u = Math.abs(phase);
        const speed = 1.5 * Math.min(Math.abs(ra0), Math.abs(ra1)) * Math.sign(ra1-ra0);
        const ra = (phase < 0 ? ra0 : ra1)*u*u*(3-2*u) + speed*phase*(1-u)**2;
        const dec = dec0 * (1 - 2*f*f*(3-2*f));
        d = V.mul(home, Math.cos(ra));
        d[0] = Math.sin(ra);
        t = V.add(V.mul(pole, Math.cos(dec)), V.mul(V.cross(d, pole), Math.sin(dec)));
      }
    }
    return {t, p, d, e: V.norm(V.cross(t, d)), polar};
  }
  let cacheChiave = null, cachePolys = null;
  function disegna(ctx, w, h, o) {
    const {t, p, d, e, polar} = mountAxes(o);
    const vw = o.view || {yaw: -0.65, pitch: 0.32};
    const cy = Math.cos(vw.yaw), sy = Math.sin(vw.yaw), cp = Math.cos(vw.pitch), sp = Math.sin(vw.pitch);
    const pier90 = o.support === 'pier90', floor = pier90 ? -2.446 : -1.7;
    const radius = pier90 ? 1.48 : 1.9, labels = radius + .2;
    // Leave room for the compass as the ground plane tilts toward the camera.
    const top = pier90 ? 1.055 : 1.68;
    const bottom = Math.max(1.1, labels * Math.abs(sp) - floor * cp);
    const sc = Math.min((w-24)/(2*labels), (h-28)/(top+bottom));
    const ox = w/2, oy = h/2 + sc*(top-bottom)/2;
    const P = v => { const X1 = v[0] * cy - v[1] * sy, Y1 = v[0] * sy + v[1] * cy;
      return [ox + X1 * sc, oy - (v[2] * cp + Y1 * sp) * sc, Y1 * cp - v[2] * sp]; };
    const chiave = [polar, o.alt.toFixed(2), o.az.toFixed(2), o.pier, o.lat, o.montatura, o.tubo, o.support, o.counterweight, o.flipProgress].join();
    const nuova = chiave !== cacheChiave;
    const polys = nuova ? [] : cachePolys;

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
    }[MONT === 'am5' ? 'zwo' : MONT] || null;
    const K = PAL || {};

    // ---------------- treppiede
    const testaT = [0, 0, -0.66];
    // PM90. A suspended 100 mm column with folding legs, spreaders and levelling screws.
    const red = [229, 44, 53], dark = [44, 50, 62], edge = [78, 87, 98];
    const shift = (pt, axis, amount) => V.add(pt, V.mul(axis, amount));
    const vertical = (a, b, r, col) => cyl([0, 0, a], [0, 0, b], r, col, 48);
    // Project the engraving with the same axes and depth as its mounting face.
    function engraving(pt, right, up, width, height, text) {
      if (!nuova) return;
      const corner = (x, y) => shift(shift(pt, right, x*width/2), up, y*height/2);
      polys.push({b:.7, pts:[corner(-1,1),corner(1,1),corner(1,-1),corner(-1,-1)],
        n:V.cross(right, up), col:C.bianco, text});
    }
    if (pier90) {
      vertical(-1.998, -.685, .1, red);
      vertical(-.697, -.66, .143, dark);
      vertical(-1.51, -1.43, .121, C.neroOpaco);
      vertical(-2.018, -1.963, .106, C.nero);
      vertical(-2.076, -2.016, .05, dark);
      for (const s of [-1,1]) engraving([s*.091,-.048,-.836],[.47,s*.883,0],Z,.119,.059,'WO');
      for (let i = 0; i < 3; ++i) {
        const q = i * 2 * Math.PI / 3 + Math.PI / 2;
        const radial = [Math.cos(q), Math.sin(q), 0], tangent = V.cross(Z, radial);
        const pos = (r, z) => shift([0, 0, z], radial, r);
        const top = pos(.169, -1.47), foot = pos(.742, floor + .102);
        const knee = V.add(V.mul(top, .36), V.mul(foot, .64));
        const brace = pos(.105, -1.99), bar = V.sub(knee, brace);
        const direction = V.norm(V.sub(foot, top));
        const pin = (pt, radius) => cyl(shift(pt, tangent, -.049), shift(pt, tangent, .049), radius, C.acciaio);
        box(pos(.123, -1.47), radial, tangent, Z, .056, .036, .033, dark);
        cyl(top, foot, .041, dark, 32);
        cyl(top, shift(top, direction, .074), .046, C.nero);
        cyl(foot, shift(foot, direction, -.059), .044, C.nero);
        pin(top, .011);
        box(shift(brace, bar, .5), V.norm(bar), tangent, V.norm(V.cross(bar, tangent)), Math.hypot(...bar)/2, .017, .018, red);
        pin(brace, .009); pin(knee, .009);
        box(pos(.785, floor + .098), radial, tangent, Z, .086, .043, .02, red);
        const F = z => pos(.83, floor + z);
        cyl(F(0), F(.08), .047, C.neroOpaco, 26, .041);
        cyl(F(.078), F(.18), .012, C.cromo);
        cyl(F(.117), F(.134), .032, C.acciaio);
        cyl(F(.17), F(.20), .04, C.cromo, 30);
        cyl(pos(.12, -.66), pos(.12, -.65), .012, C.acciaio);
      }
    } else {
      const harmonic = MONT === 'zwo' || MONT === 'am5';
      for (let k = 0; k < 3; k++) {
        const q = k * 2 * Math.PI / 3 + Math.PI / 2, dir = [Math.cos(q), Math.sin(q), 0];
        const piede = [dir[0] * .85, dir[1] * .85, -1.7], att = [dir[0] * .17, dir[1] * .17, -0.74];
        const mezzo = V.add(V.mul(att, .45), V.mul(piede, .55));
        const rg = harmonic ? .036 : .04;
        cyl(att, mezzo, rg, K.legUp, 12);
        cyl(mezzo, V.add(mezzo, V.mul(V.norm(V.sub(piede, att)), .06)), rg + .006, K.clamp, 12);
        cyl(mezzo, piede, harmonic ? .03 : .031, K.leg, 12);
        cyl(V.sub(piede, V.mul(V.norm(V.sub(piede, att)), .1)), piede, .04, MONT === 'celestron' ? C.nero : K.clamp, 12);
        cyl(att, V.add(att, [0, 0, .08]), .06, K.testa, 12);
        if (!harmonic) cyl([dir[0] * .08, dir[1] * .08, -1.06], V.add(V.mul(att, .6), V.mul(piede, .4)), .014, MONT === 'celestron' ? C.acciaio : C.bianco, 6);
      }
      if (!harmonic) {
        cyl([0, 0, -1.08], [0, 0, -1.05], .2, MONT === 'celestron' ? C.neroOpaco : C.bianco, 30);
        for (let k = 0; k < 6; k++) { const q = k * Math.PI / 3; cyl([Math.cos(q) * .13, Math.sin(q) * .13, -1.048], [Math.cos(q) * .13, Math.sin(q) * .13, -1.046], .035, C.nero, 10); }
        cyl([0, 0, -1.05], [0, 0, -.8], .025, C.acciaio, 8);
      }
      cyl([0, 0, -0.8], testaT, .2, K.testa, 30);
    }

    let sella;
    // ZWO AM5. The wedge is fixed to the pier, the DEC housing rotates about
    // the polar axis. Only the saddle, rail and optics turn about DEC.
    if (MONT === 'am5') {
      const upPole = o.lat < 0 ? V.mul(p, -1) : p;
      const pivot = [0, -.046, -.484], R = s => shift(pivot, upPole, s);
      vertical(-.66, -.627, .132, C.nero);
      vertical(-.627, -.60, .123, red);
      for (const side of [-1, 1]) {
        const B = x => shift(pivot, X, x * side);
        box(shift(B(.103), Z, -.056), X, Y, Z, .018, .077, .064, red);
        cyl(B(.083), B(.123), .078, red, 42);
        cyl(B(.123), B(.133), .044, C.rossoScuro, 32);
        cyl(B(.133), B(.15), .024, C.nero);
        cyl(B(.15), B(.155), .012, C.cromo);
        box(shift(B(.14), Y, -.04), X, Y, Z, .011, .049, .01, C.nero);
      }
      cyl([0,-.10,-.577], [0,-.204,-.577], .015, C.acciaio);
      cyl([0,-.19,-.577], [0,-.23,-.577], .038, dark);
      cyl(R(-.083), R(.119), .086, dark, 40);
      cyl(R(.086), R(.143), .101, C.nero, 36);
      const center = R(.236), lateral = V.norm(V.cross(upPole, d));
      const D = a => shift(center, d, a);
      box(center, upPole, lateral, d, .112, .11, .119, red);
      box(R(.352), upPole, lateral, d, .012, .11, .119, dark);
      for (const s of [-1,1]) {
        const side = shift(center,lateral,s*.112);
        engraving(side,V.mul(upPole,s),d,.125,.056,'AM5');
        for (const corner of [-.086,.086]) {
          const stud = shift(shift(side,d,corner),upPole,-.086);
          cyl(stud,shift(stud,lateral,s*.005),.007,C.acciaio);
        }
      }
      for (const i of [-1, 1]) for (const j of [-1, 1]) {
        const corner = shift(shift(R(.364), lateral, i * .088), d, j * .094);
        cyl(corner, shift(corner, upPole, .006), .007, C.acciaio);
      }
      cyl(D(.115), D(.204), .087, dark, 42);
      cyl(D(.193), D(.21), .093, C.nero, 42);
      sella = D(.236);
      box(sella, t, e, d, .139, .095, .032, red);
      for (const z of [-.08, .08]) {
        const knob = l => shift(shift(sella, t, z), e, l);
        cyl(knob(.09), knob(.135), .013, C.acciaio);
        cyl(knob(.117), knob(.15), .03, C.neroOpaco);
        cyl(knob(.15), knob(.155), .012, C.acciaio);
      }
      cyl(D(-.119), D(-.144), .052, C.acciaio, 30);
      if (o.counterweight === 'black5') {
        const start = .144, end = .80, mid = (start + end) / 2;
        const shaft = x => D(-x);
        cyl(shaft(start), shaft(mid-.066), .021, C.cromo, 24);
        cyl(shaft(mid+.066), shaft(end), .021, C.cromo, 24);
        // A single black 5 kg disc, with a bevel on each face and a lock screw.
        const weight = [30, 34, 41];
        cyl(shaft(mid-.066), shaft(mid-.055), .122, dark, 48, .137);
        cyl(shaft(mid-.055), shaft(mid+.055), .137, weight, 48);
        cyl(shaft(mid+.055), shaft(mid+.066), .137, dark, 48, .122);
        const screw = a => shift(shaft(mid), upPole, a);
        cyl(screw(.13), screw(.169), .009, C.acciaio);
        cyl(screw(.162), screw(.19), .023, C.neroOpaco);
        cyl(shaft(end), shaft(end+.023), .041, C.neroOpaco);
      }
    } else if (MONT === 'zwo') {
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
    if (['cat91','cat91red','cat91grey'].includes(TUBO)) {
      // CAT 91 WIFD. Rear rotator, twin rings and bridge, internal focuser,
      // dew shield and exposed objective. Tube length 556 mm, aperture 91 mm.
      const tube = TUBO === 'cat91red' ? red : TUBO === 'cat91grey' ? C.acciaioScuro : dark;
      const trim = TUBO === 'cat91' ? red : C.neroOpaco;
      const axis = shift(sella, d, .24);
      T = s => shift(axis, t, s);
      const barrel = (a, b, r, color) => cyl(T(a), T(b), r, color, 52);
      box(shift(T(.015), d, -.183), t, e, d, .302, .075, .022, C.neroOpaco);
      box(shift(T(-.023), d, .182), t, e, d, .151, .035, .013, trim);
      barrel(-.437, -.394, .095, C.nero);
      barrel(-.394, -.374, .107, edge);
      barrel(-.374, -.355, .111, trim);
      barrel(-.355, .155, .112, tube);
      for (const u of [-.128, .082]) {
        cyl(T(u-.021), T(u+.021), .131, trim, 25);
        for (const sign of [-1,1])
          box(shift(T(u), d, sign*.142), t, e, d, .022, .048, .03, trim);
        const clamp = h => shift(shift(T(u), e, .114), d, h);
        cyl(clamp(-.012), clamp(.062), .01, C.acciaio);
        cyl(clamp(.05), clamp(.101), .016, C.cromo);
      }
      barrel(.155, .281, .124, C.neroOpaco);
      for (const sign of [-1, 1]) {
        const dial = x => shift(shift(T(.212), d, -.04), e, sign*x);
        cyl(dial(.081), dial(.141), .054, C.nero, 28);
        cyl(dial(.141), dial(.161), .047, edge, 28);
        cyl(dial(.161), dial(.169), .042, red, 28);
      }
      barrel(.281, .316, .131, edge);
      barrel(.316, .329, .129, C.nero);
      barrel(.329, .618, .128, tube);
      for (const s of [-1,1])
        engraving(shift(T(.474),e,s*.132),V.mul(t,s),d,.218,.046,'CAT 91');
      barrel(.618, .675, .13, trim);
      barrel(.675, .678, .116, C.nero);
      cylD(T(.678), T(.68), .091, C.vetro, 52);
      camera(T(-.437), V.mul(t, -1));
      fronte = T(.68); punta = T(.57);
    } else if (TUBO === 'newton') {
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
    for (let i = 0; i <= 72; i++) { const q = i / 72 * Math.PI * 2, s = P([Math.sin(q) * radius, Math.cos(q) * radius, floor]); i ? ctx.lineTo(s[0], s[1]) : ctx.moveTo(s[0], s[1]); }
    ctx.stroke();
    const s0 = P(fronte), s1 = P(V.add(fronte, V.mul(t, 1.7)));
    const g = ctx.createLinearGradient(s0[0], s0[1], s1[0], s1[1]); g.addColorStop(0, (col.acc || '#8b7bff') + '88'); g.addColorStop(1, (col.acc || '#8b7bff') + '00');
    ctx.strokeStyle = g; ctx.lineWidth = 2; ctx.setLineDash([4, 5]); ctx.beginPath(); ctx.moveTo(s0[0], s0[1]); ctx.lineTo(s1[0], s1[1]); ctx.stroke(); ctx.setLineDash([]);

    if (nuova) { cacheChiave = chiave; cachePolys = polys; }
    // ---------------- pittura (dal fondo verso chi guarda)
    const vista = V.norm([-(sy * cp), -(cy * cp), sp]);
    const luce = V.norm(V.add([-.65 * cy, .65 * sy, .69], V.mul(vista,.55)));
    const mezzo = V.norm(V.add(luce, vista));
    const pr = [];
    for (const q of polys) {
      if (V.dot(q.n, vista) < 0) continue;                        // faccia girata: non si vede
      const pts = q.pts.map(P); let z = 0; for (const y of pts) z += y[2];
      pr.push({q, s: pts, z: z / pts.length - (q.b || 0) * .09});
    }
    pr.sort((x, y) => y.z - x.z);
    for (const {q, s: qs} of pr) {
      if (q.text) {
        const [a,b,,c] = qs;
        if (Math.hypot(b[0]-a[0],b[1]-a[1]) < 9 || V.dot(q.n,vista)<.18) continue;
        ctx.save();
        ctx.font = 'bold 30px system-ui'; ctx.fillStyle = o.rosso ? '#ef3838' : '#f0f5ffdb';
        ctx.textBaseline = 'middle'; ctx.textAlign = 'center';
        const width = ctx.measureText(q.text).width;
        ctx.transform((b[0]-a[0])/width,(b[1]-a[1])/width,(c[0]-a[0])/30,(c[1]-a[1])/30,a[0],a[1]);
        ctx.fillText(q.text,width/2,15); ctx.restore();
        continue;
      }
      const dif = Math.max(0, V.dot(q.n, luce));
      const rif = q.col === C.vetro ? 0 : Math.pow(Math.max(0, V.dot(mezzo, q.n)), 18) * 60;  // riflesso
      const k = .56 + .58 * dif;
      const rim = Math.pow(1 - Math.abs(V.dot(q.n, vista)), 3) * 72;
      let [r, gg, b] = q.col.map(c => Math.min(255, c * k + rif + rim));
      if (o.rosso) { const l = (r + gg + b) / 3; r = l * 1.1; gg = l * .18; b = l * .15; }
      ctx.fillStyle = `rgb(${r | 0},${gg | 0},${b | 0})`; ctx.strokeStyle = ctx.fillStyle; ctx.lineWidth = .6;
      ctx.beginPath(); qs.forEach((s, i) => i ? ctx.lineTo(s[0], s[1]) : ctx.moveTo(s[0], s[1])); ctx.closePath(); ctx.fill(); ctx.stroke();
    }
    ctx.font = '600 12px Segoe UI, system-ui'; ctx.textAlign = 'center';
    for (const [nm, q] of [['N', 0], ['E', 90], ['S', 180], [o.ovest || 'O', 270]]) {
      const r = q * Math.PI / 180, s = P([Math.sin(r) * labels, Math.cos(r) * labels, floor]);
      ctx.lineWidth = 3; ctx.strokeStyle = '#0c1824'; ctx.strokeText(nm, s[0], s[1] + 4);
      ctx.fillStyle = nm === 'N' ? (col.nord || '#ff4f8b') : (col.testo || '#647089');
      ctx.fillText(nm, s[0], s[1] + 4);
    }
    if (o.freccia) {
      const c = P(punta); ctx.font = '700 13px Segoe UI, system-ui'; ctx.fillStyle = col.testoForte || '#e7ecf5'; ctx.fillText(o.freccia, c[0], c[1] - 22);
    }
  }
  glob.Montatura3D = {disegna, mountAxes, V};
})(typeof window !== 'undefined' ? window : globalThis);

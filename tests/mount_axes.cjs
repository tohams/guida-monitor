'use strict';

// No canvas, browser, or network needed. Run with node tests/mount_axes.cjs.
const assert = require('node:assert/strict');
require('../ui/mount3d.js');
const { mountAxes } = globalThis.Montatura3D;
const radians = degrees => degrees * Math.PI / 180;
const dot = (a, b) => a.reduce((sum, v, i) => sum + v * b[i], 0);
const opposite = v => v.map(x => -x);

function close(actual, expected) {
  assert.ok(Math.abs(actual - expected) < 1e-9, actual + ' differs from ' + expected);
}

function vector(actual, expected) {
  assert.equal(actual.length, 3);
  actual.forEach((component, i) => close(component, expected[i]));
}

function axes(lat, alt, az, pier) {
  const result = mountAxes({lat, alt, az, pier});
  const {t, p, d, e} = result;
  for (const axis of [t, p, d, e]) close(Math.hypot(...axis), 1);
  for (const [a, b] of [[t, d], [t, e], [d, e], [p, d]]) close(dot(a, b), 0);
  vector(e, [t[1]*d[2] - t[2]*d[1], t[2]*d[0] - t[0]*d[2], t[0]*d[1] - t[1]*d[0]]);
  return result;
}

// At home the telescope points at the visible pole. The saddle stays above
// the RA axis and the counterweight below it, regardless of pier indication.
for (const lat of [0, 30, 65, -32]) {
  const sin = Math.sin(radians(lat)), cos = Math.cos(radians(lat));
  const sign = lat < 0 ? -1 : 1;
  const az = lat < 0 ? 180 : 0;
  for (const pier of ['East', 'West', null]) {
    for (const drift of [0, -0.0002, 0.0002]) {
      const a = axes(lat, Math.abs(lat) + drift, (az + drift + 360) % 360, pier);
      assert.equal(a.polar, true);
      vector(a.p, [0, cos, sin]);
      vector(a.t, [0, sign * cos, sign * sin]);
      vector(a.d, [0, -sin, cos]);
      vector(a.e, [sign, 0, 0]);
      assert.ok(opposite(a.d)[2] < 0);
    }
  }
}

// True south at the same altitude is an ordinary target at this northern site.
const south = axes(30, 30, 180, 'West');
assert.equal(south.polar, false);
vector(south.t, [0, -Math.sqrt(3) / 2, 0.5]);
vector(south.d, [-1, 0, 0]);
vector(axes(30, 0, 90, 'East').t, [1, 0, 0]);
vector(axes(30, 0, 270, 'West').t, [-1, 0, 0]);

// Away from the singularity a pier change rolls the assembly, not its pointing.
for (const [alt, az] of [[30.01, 0], [45, 120], [41, 248], [52, 180.2]]) {
  const east = axes(30, alt, az, 'East');
  const west = axes(30, alt, az, 'West');
  assert.equal(east.polar, false);
  assert.equal(west.polar, false);
  vector(east.t, west.t);
  vector(east.d, opposite(west.d));
  vector(east.e, opposite(west.e));
  assert.ok(east.d[0] > 0 && west.d[0] < 0);
}

// The demo goes through the counterweight-down pose and reacquires its target.
for (const lat of [45, -32]) {
  for (const pier of ['East', 'West']) {
    const pose = flipProgress => mountAxes({lat, alt:52, az:180.2, pier, flipProgress});
    const original = pose(0), home = pose(.5), finish = pose(1);
    const other = axes(lat, 52, 180.2, pier==='East'?'West':'East');
    vector(home.t, lat<0?opposite(home.p):home.p);
    close(home.d[2], Math.cos(radians(lat)));
    vector(finish.t, original.t);
    vector(finish.d, other.d);
    vector(finish.e, other.e);
    let previous = original;
    for (let i=1; i<=100; i++) {
      const current = pose(i/100);
      close(dot(current.d, current.p), 0);
      close(dot(current.t, current.d), 0);
      assert.ok(dot(previous.d, current.d)>.99 && dot(previous.t, current.t)>.99);
      previous = current;
    }
  }
}

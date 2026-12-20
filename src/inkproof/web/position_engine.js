'use strict';
// Solve for decimal positions from one row-major gray8 crop. No page,
// transcription, glyph bank, DOM or network access is needed.
const PositionEngine = (() => {
  function check(ok, message) {
    if (!ok) throw Error(message);
  }

  const integer = (v, lo, hi) => Number.isInteger(v) && lo <= v && v <= hi;

  function pixels(gray) {
    check((gray instanceof Uint8Array || gray instanceof Uint8ClampedArray) && gray.length,
      'Use a nonempty 8-bit grayscale crop.');
  }

  function encode(bytes) {
    let data = '';
    for (let i = 0; i < bytes.length; i += 4096) {
      data += String.fromCharCode(...bytes.subarray(i, i + 4096));
    }
    return btoa(data);
  }

  // Keep solving synchronous. Bind an export to the exact samples used by
  // solve(), even if the caller has since reused its image buffer.
  async function receipt(result) {
    check(globalThis.crypto?.subtle, 'Export needs Web Crypto. Open locally or over HTTPS.');
    const record = {...result};
    const raw = Uint8Array.from(atob(record.source), c => c.charCodeAt(0));
    const digest = new Uint8Array(await globalThis.crypto.subtle.digest('SHA-256', raw));
    record.sha256 = Array.from(digest, x => x.toString(16).padStart(2, '0')).join('');
    return record;
  }

  function levelsFor(gray, tonal) {
    pixels(gray);
    const counts = new Uint32Array(256);
    for (const value of gray) counts[value]++;
    if (!tonal && counts[0] && counts[255]
        && 100 * (counts[0] + counts[255]) >= 98 * gray.length) {
      return [191, 239];
    }
    function quantile(rank) {
      let v = 0;
      while (rank > counts[v]) rank -= counts[v++];
      return v;
    }
    const lo = quantile(Math.ceil(gray.length / 50));
    const hi = quantile(Math.ceil(9 * gray.length / 10));
    const range = hi - lo;
    if (range < 36) return null;
    return tonal
      ? [lo + Math.floor(40 * range / 100), lo + Math.floor(66 * range / 100)]
      : [lo + Math.floor(range / 2), hi - Math.floor(3 * range / 10)];
  }

  const band = gray => levelsFor(gray, true);
  const contrast = gray => levelsFor(gray, false);

  // Trim one percent of certain ink samples at each end, in row order.
  // Every exposure and position must use this same registration.
  function register(gray, w, h, ink, style) {
    const rows = new Uint16Array(h);
    let total = 0;
    for (let i = 0; i < gray.length; i++) {
      if (gray[i] <= ink) {
        rows[Math.floor(i / w)]++;
        total++;
      }
    }
    if (!total) return null;
    let top = 0, bottom = h;
    let trim = Math.floor(total / 100);
    while (rows[top] <= trim) trim -= rows[top++];
    trim = Math.floor(total / 100);
    while (rows[bottom - 1] <= trim) trim -= rows[--bottom];
    const height = bottom - top;
    if (height < 7) return null;
    const margin = Math.floor(height / 5), limit = Math.ceil(2 * height / 3);
    const point = style === 'raised'
      ? [Math.max(0, top - margin), top + limit]
      : [top + Math.floor(2 * height / 5), Math.min(h, bottom + margin)];
    return {body: [top + margin, bottom - margin], point, max_width: limit,
      vertical_extent: [top, bottom]};
  }

  // A bank records maximum savings relative to making every pixel paper.
  // gain[k,x] is for k digits contained in the first x columns, with no
  // required right margin. Save the final interval for reconstructing ties.
  function bank(w, n) {
    return Array.from({length: n + 1}, () => ({
      gain: new Int32Array(w + 1),
      left: new Uint16Array(w + 1),
      right: new Uint16Array(w + 1)
    }));
  }

  function extend(paths, edge, w, reverse) {
    const stride = w + 1, step = reverse ? -stride : 1;
    for (let k = 1; k < paths.length; k++) {
      const previous = paths[k - 1].gain, current = paths[k];
      const first = 2 * (k - 1);
      // For starts x < y, the extra missing rows at y can only disappear
      // as r grows. The empty-column difference stays constant. In
      // max(missing, empty), x switches to the empty branch first, so
      // repairs(y,r) - repairs(x,r) never increases. All other differences
      // are independent of r. Thus the earliest optimal start never moves
      // left, and a midpoint bounds both subproblems in O(w log w) per digit.
      function endings(lo, hi, from, to) {
        const r = (lo + hi) >> 1, stop = Math.min(r - 1, to);
        let best = -Infinity, left = from;
        let index = reverse ? (w - from) * stride + w - r : r * stride + from;
        for (let l = from; l <= stop; l++, index += step) {
          // Reserve column l-1 for the blank between two consecutive runs.
          const gain = edge[index] + (k === 1 ? 0 : previous[l - 1]);
          if (gain > best) {
            best = gain;
            left = l;
          }
        }
        current.gain[r] = best;
        current.left[r] = left;
        if (lo < r) endings(lo, r - 1, from, left);
        if (hi > r) endings(r + 1, hi, left, to);
      }
      endings(first + 1, w, first, w - 1);
      // Allow trailing whitespace. Keep the earlier endpoint on a tie.
      for (let r = first + 1; r <= w; r++) {
        if (r > first + 1 && current.gain[r - 1] >= current.gain[r]) {
          current.gain[r] = current.gain[r - 1];
          current.left[r] = current.left[r - 1];
          current.right[r] = current.right[r - 1];
        } else current.right[r] = r;
      }
    }
  }

  function trace(paths, k, x, w, reverse = false) {
    const spans = [];
    for (; k; k--) {
      const l = paths[k].left[x], r = paths[k].right[x];
      spans.push(reverse ? [w - r, w - l] : [l, r]);
      x = l - 1;
    }
    return reverse ? spans : spans.reverse();
  }

  // Reuse all quadratic and path storage over the threshold search.
  function fitter(gray, w, h, n, zones) {
    const [a, b] = zones.body, [top, bottom] = zones.point;
    const edge = new Int32Array((w + 1) ** 2);
    const front = bank(w, n), back = bank(w, n);
    const last = new Int16Array(h), ends = new Uint16Array(w);
    const prefix = () => new Int32Array(w + 1);
    const dark = prefix(), empty = prefix();
    const pointDark = prefix(), pointEmpty = prefix(), pointPossible = prefix();

    function intervals(ink, paper) {
      last.fill(-1);
      ends.fill(0);
      for (let x = 0; x < w; x++) {
        let certain = 0, possible = 0, dot = 0, allowed = 0;
        for (let y = 0; y < h; y++) {
          const v = gray[y * w + x];
          if (v >= paper) continue;
          possible++;
          if (v <= ink) certain++;
          if (top <= y && y < bottom) {
            allowed++;
            if (v <= ink) dot++;
          }
          if (a <= y && y < b) {
            if (last[y] >= 0) ends[last[y]]--;
            last[y] = x;
            ends[x]++;
          }
        }
        const r = x + 1;
        dark[r] = dark[x] + certain;
        empty[r] = empty[x] + (possible === 0);
        pointDark[r] = pointDark[x] + dot;
        pointEmpty[r] = pointEmpty[x] + (allowed === 0);
        pointPossible[r] = pointPossible[x] + allowed;
        // A body row is covered iff its last possible pixel is at or
        // after l. Each new pixel can repair one missing row and column
        // together. This histogram builds every digit gain in O(wh+w²).
        let missing = b - a;
        for (let l = x; l >= 0; l--) {
          missing -= ends[l];
          edge[r * (w + 1) + l] = dark[r] - dark[l] - Math.max(missing, empty[r] - empty[l]);
        }
      }
    }

    return function fit(ink, paper) {
      const rows = Array.from({length: n + 1}, (_, i) => ({
        position: i - 1, distance: null, spans: []
      }));
      if (w < 2 * n - 1) return rows;
      intervals(ink, paper);
      extend(front, edge, w, false);
      rows[0].distance = dark[w] - front[n].gain[w];
      rows[0].spans = trace(front, n, w, w);
      if (w < 2 * n + 1) return rows;
      extend(back, edge, w, true);
      for (let j = 0; j < n; j++) {
        const suffix = back[n - j].gain, end = w - 2 * (n - j);
        let best = -Infinity, left, right;
        // Point zone height is at least five. Even a one-column point
        // can hold the required three samples. Leave a gap on each side
        // where digits are present. There is no trailing point slot.
        for (let l = 2 * j; l < end; l++) {
          const before = j ? front[j].gain[l - 1] : 0;
          const stop = Math.min(end, l + zones.max_width);
          for (let r = l + 1; r <= stop; r++) {
            const repairs = Math.max(pointEmpty[r] - pointEmpty[l],
              3 - (pointPossible[r] - pointPossible[l]));
            const gain = before + pointDark[r] - pointDark[l] - repairs + suffix[w - r - 1];
            if (gain > best) {
              best = gain;
              left = l;
              right = r;
            }
          }
        }
        rows[j + 1].distance = dark[w] - best;
        rows[j + 1].spans = [...trace(front, j, left - 1, w), [left, right],
          ...trace(back, n - j, w - right - 1, w, true)];
      }
      return rows;
    };
  }

  // Every q in [l,r] admits only completions allowed by the relaxation
  // [l-g,r+g+1]. A single threshold class attains that bound. Record a
  // complete partition so a verifier can check even the pruned ranges.
  function exposure(gray, record, fit, free) {
    const [lo, hi] = record.thresholds, g = record.drift;
    const present = new Uint8Array(256);
    for (const value of gray) present[value] = 1;
    const edges = [lo];
    for (let q = lo + 1; q <= hi; q++) {
      if (present[q - g] || present[q + g]) edges.push(q);
    }
    edges.push(hi + 1);
    const trials = free.map(({position, distance}) => ({
      position, free_distance: distance, threshold: null, distance: null, spans: []
    }));
    record.cover = [];
    record.level_classes = edges.length - 1;
    record.interval_solves = 0;
    function visit(i, j) {
      const l = edges[i], r = edges[j] - 1;
      const rows = l === lo && r === hi ? free : fit(l - g, r + g + 1);
      record.interval_solves++;
      let split = false;
      for (let k = 0; k < rows.length; k++) {
        const {distance, spans} = rows[k], trial = trials[k];
        if (distance === null || (trial.distance !== null && distance >= trial.distance)) continue;
        if (j === i + 1) Object.assign(trial, {distance, spans, threshold: l});
        else split = true;
      }
      if (split) {
        const mid = Math.floor((i + j) / 2);
        visit(i, mid);
        visit(mid, j);
      } else {
        record.cover.push([l, r, rows.map(t => t.distance)]);
      }
    }
    visit(0, edges.length - 1);
    return trials;
  }

  function witness(gray, w, h, zones, trial, ink, paper) {
    const mask = new Uint8Array(gray.length);
    const columns = new Uint8Array(w);
    trial.spans.forEach(([l, r], index) => {
      const point = index === trial.position;
      const [top, bottom] = point ? zones.point : [0, h];
      const rows = [], cols = [];
      let count = 0;
      for (let y = top; y < bottom; y++) {
        const initial = count;
        for (let x = l; x < r; x++) {
          const i = y * w + x;
          if (gray[i] < paper) {
            mask[i] = columns[x] = 1;
            count++;
          }
        }
        if (!point && count === initial && zones.body[0] <= y && y < zones.body[1]) rows.push(y);
      }
      for (let x = l; x < r; x++) if (!columns[x]) cols.push(x);
      for (let i = 0; i < Math.max(rows.length, cols.length); i++) {
        mask[(rows[i] ?? top) * w + (cols[i] ?? l)] = 1;
        count++;
      }
      if (point) {
        for (let y = top; y < bottom && count < 3; y++) {
          for (let x = l; x < r && count < 3; x++) {
            const i = y * w + x;
            if (!mask[i]) {
              mask[i] = 1;
              count++;
            }
          }
        }
      }
    });
    const packed = new Uint8Array(Math.ceil(gray.length / 8));
    let edits = 0;
    for (let i = 0; i < gray.length; i++) {
      if (mask[i] ? gray[i] >= paper : gray[i] <= ink) edits++;
      packed[i >> 3] |= mask[i] << (7 - (i & 7));
    }
    check(edits === trial.distance, 'The mask does not attain the reported edit count.');
    return encode(packed);
  }

  // Optional sparse certificate. Each island has more ink samples than
  // can be erased. Each separating gap has more columns than can be filled.
  function separation(gray, record) {
    const {digits: n, position, zones, size: [w, h], levels: [ink, paper]} = record;
    const k = record.budget + 1;
    if (k * n > w) return null;
    const min = new Uint8Array(w).fill(255);
    for (let i = 0; i < gray.length; i++) min[i % w] = Math.min(min[i % w], gray[i]);
    const islands = [];
    for (let x = 0; x < w;) {
      if (min[x] >= paper) {
        x++;
        continue;
      }
      const l = x;
      let marked = false;
      while (x < w && min[x] < paper) {
        if (min[x] <= ink) marked = true;
        x++;
      }
      if (marked) islands.push([l, x]);
    }
    if (islands.length !== n + 1) return null;
    const anchors = [], barriers = [];
    for (let i = 0; i <= n; i++) {
      const [l, r] = islands[i], group = [];
      for (let y = 0; y < h && group.length < k; y++) {
        if (i !== position && i !== n && zones.point[0] <= y && y < zones.point[1]) continue;
        for (let x = l; x < r && group.length < k; x++) {
          if (gray[y * w + x] <= ink) group.push([x, y]);
        }
      }
      if (group.length < k) return null;
      anchors.push(group);
      if (i) {
        const gap = [];
        for (let x = islands[i - 1][1]; x < l && gap.length < k; x++) {
          if (min[x] >= paper) gap.push(x);
        }
        if (gap.length < k) return null;
        barriers.push(gap);
      }
    }
    return {anchors, barriers, observations: k * (n * h + n + 1)};
  }

  function solve(gray, w, h, digits,
    {style = 'baseline', levels = null, budget = 2, drift = null} = {}) {
    pixels(gray);
    check(integer(w, 1, 256) && integer(h, 1, 128) && w * h === gray.length,
      'Use a matching grayscale crop up to 256 by 128 pixels.');
    check(integer(digits, 1, 12), 'Use 1 to 12 digits.');
    check(integer(budget, 0, 32768), 'Use an integer budget from 0 to 32,768.');
    check(style === 'baseline' || style === 'raised', 'Use baseline or raised style.');
    const shared = drift !== null;
    check(!shared || integer(drift, 0, 127), 'Use an integer drift from 0 to 127.');
    if (levels === null) levels = contrast(gray);
    else {
      check(Array.isArray(levels) && levels.length === 2 && integer(levels[0], 0, 254)
        && integer(levels[1], 1, 255) && levels[0] < levels[1],
        'Choose ordered byte thresholds for certain ink and paper.');
      levels = [...levels];
    }
    const record = {schema: shared ? 'inkproof.exposure/1' : 'inkproof.positions/1',
      size: [w, h], digits, style, budget, levels, status: 'abstain', position: null,
      compatible: [], trials: [], source: encode(gray)};
    if (shared) record.drift = drift;
    if (!levels) return {...record, reason: 'low_contrast'};
    const [ink, paper] = levels;
    if (shared) {
      const low = ink + drift, high = paper - 1 - drift;
      check(low <= high, 'This drift leaves no shared threshold.');
      record.thresholds = [low, high];
    }
    const zones = register(gray, w, h, ink, style);
    if (!zones) return {...record, reason: 'short'};
    if (shared) {
      check((paper - ink - 2 * drift) * w * w * (h + digits) <= 300000000,
        'Use a narrower exposure range or a smaller crop.');
    }
    record.zones = zones;
    record.uncertain = 0;
    for (const v of gray) if (ink < v && v < paper) record.uncertain++;
    const fit = fitter(gray, w, h, digits, zones), free = fit(ink, paper);
    record.trials = shared ? exposure(gray, record, fit, free) : free;
    const feasible = t => t.distance !== null && t.distance <= budget;
    for (const t of record.trials) {
      if (shared) {
        const valid = t.free_distance === null ? t.distance === null
          : t.distance !== null && t.distance >= t.free_distance;
        check(valid, 'Shared exposure disagrees with the independent-pixel lower bound.');
      }
      if (t.distance === null) continue;
      if (feasible(t)) record.compatible.push(t.position);
      const a = shared ? t.threshold - drift : ink;
      const b = shared ? t.threshold + drift + 1 : paper;
      t.mask = witness(gray, w, h, zones, t, a, b);
    }
    if (record.compatible.length === 1) {
      record.position = record.compatible[0];
      record.status = 'unique';
      record.reason = 'only_compatible_position';
      if (record.position >= 0 && free.filter(feasible).length === 1) {
        const proof = separation(gray, record);
        if (proof) record.separation = proof;
      }
    } else {
      record.reason = record.compatible.length ? 'ambiguous' : 'outside_model';
    }
    return record;
  }

  // The exact union over all partial releases of edge-connected ink.
  // Keep the original frame. A released dark sample becomes optional on
  // the union, whereas the far endpoint treats all suspects as paper.
  function ownership(record,rim=1){
    check(record.zones&&record.levels&&record.schema==='inkproof.positions/1',
      'Check an independent-pixel fit first.');
    check(integer(rim,0,256),'Invalid rim width.');
    const [w,h]=record.size, [lo,hi]=record.levels;
    const gray=Uint8Array.from(atob(record.source),c=>c.charCodeAt(0));
    const queue=[],mask=new Uint8Array(w*h);
    const add=i=>{
      if(!mask[i]&&gray[i]<hi){mask[i]=1;queue.push(i);}
    };
    for(let y=0;y<h;y++)for(let x=0;x<w;x++){
      if(x<rim||w-1-x<rim||y<rim||h-1-y<rim)add(x+y*w);
    }
    for(let i=0;i<queue.length;i++){
      const x=queue[i]%w,y=Math.floor(queue[i]/w);
      for(let r=Math.max(0,y-1);r<=Math.min(h-1,y+1);r++)
        for(let col=Math.max(0,x-1);col<=Math.min(w-1,x+1);col++)add(col+r*w);
    }
    function run(away){
      const samples=gray.map((v,i)=>mask[i]?(away?255:128):v<=lo?0:v>=hi?255:128);
      const trials=fitter(samples,w,h,record.digits,record.zones)(80,176);
      const compatible=[];
      for(const trial of trials){
        if(trial.distance===null)continue;
        if(trial.distance<=record.budget)compatible.push(trial.position);
        trial.mask=witness(samples,w,h,record.zones,trial,80,176);
      }
      return {compatible,trials};
    }
    const flexible=run(false),removed=run(true);
    const position=record.compatible.length===1&&flexible.compatible.length===1&&
      removed.compatible.length===1?flexible.compatible[0]:null;
    return {flexible,removed,mask,affected:queue.filter(i=>gray[i]<=lo).length,position};
  }

  return Object.freeze({solve, receipt, band, contrast, register, ownership});
})();
if (typeof module !== 'undefined' && module.exports) module.exports = PositionEngine;

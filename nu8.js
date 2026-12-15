// Pure logic for the NU8 readiness page: the dates that matter and the branch-ID names. No DOM, no network, no clock:
// app.js renders what these return (as text, never as HTML), and nu8.test.js tests them with `node --test nu8.test.js`.
"use strict";

const NU8 = (() => {
  // ZIP 280 (Draft) at zcash/zips@a8afa34: CONSENSUS_BRANCH_ID 0x42E13092, Testnet 4,726,000, Mainnet 3,685,000 (zips#1569).
  const NU8_BRANCH_ID = "0x42E13092";
  const NU8_TESTNET_HEIGHT = 4_726_000;
  const NU7_MAINNET_HEIGHT = 3_543_405;
  const SPACING = 25; // seconds per block since NU7 (ZIP 218); Zebra's halt estimates use the same spacing
  const ZIP = "https://zips.z.cash/zip-0280";
  const ZEBRA = "https://github.com/ZcashFoundation/zebra/blob";

  // Consensus branch IDs, from Zebra 8.0.0-rc.0 zebra-chain/src/parameters/network_upgrade.rs (CONSENSUS_BRANCH_IDS).
  const BRANCH_IDS = {
    "5ba81b19": "Overwinter", "76b809bb": "Sapling", "2bb40e60": "Blossom", f5b9230b: "Heartwood",
    e9ff75a6: "Canopy", c2d6d0b4: "NU5", c8e71055: "NU6", "4dec4df0": "NU6.1", "5437f330": "NU6.2",
    "37a5165b": "NU6.3", "77190ad9": "NU7", "42e13092": "NU8",
  };

  function branchName(hex) {
    const k = String(hex || "").toLowerCase().replace(/^0x/, "").replace(/_/g, "");
    return Object.prototype.hasOwnProperty.call(BRANCH_IDS, k) ? BRANCH_IDS[k] : null;
  }

  // Mainnet halts built into Zebra releases (zebrad/src/components/sync/end_of_support.rs at each tag). Each runs up to
  // and including `height` and stops when the tip goes past it.
  const HALTS = [
    { release: "Zebra 7.3.0", height: 3_676_768, about: "about 14 December", tag: "v7.3.0", line: 29 },
    { release: "Zebra 8.0.0-rc.0 and rc.1", height: 3_680_355, about: "about 15 December, 19:00 UTC", tag: "v8.0.0-rc.0", line: 29 },
    { release: "Zebra 7.2.0 and 7.0.0", height: 3_684_728, about: "about 17 December", tag: "v7.2.0", line: 30 },
    { release: "Zebra 8.0.0", height: 3_777_123, about: "about 12 January 2027, 19:00 UTC", tag: "v8.0.0", line: 29 },
  ];

  function fmt(n) { return Number(n).toLocaleString("en-US"); }

  function left(height, tip) {
    if (tip == null) return null;
    const blocks = height - tip;
    return { blocks, hours: Math.round((blocks * SPACING) / 3600) };
  }

  function haltItem(h, tip) {
    const l = left(h.height, tip);
    const status = l && l.blocks < 0 ? "passed" : "upcoming";
    const lines = [`${h.release} ${h.release.includes(" and ") ? "stop" : "stops"} on Mainnet after block ${fmt(h.height)} (${h.about}) and will not restart. Upgrade to a later release before then.`];
    if (l && l.blocks >= 0) lines.push(`${fmt(l.blocks)} blocks to go from the last reading (about ${fmt(l.hours)} hours at 25 seconds a block).`);
    else if (l) lines.push(`The Mainnet tip (${fmt(tip)}) is past this height, so this release has stopped.`);
    else lines.push("The Mainnet tip could not be read in the last check.");
    return { id: `halt-${h.tag}`, title: `${h.release}: Mainnet halt`, status, lines,
      links: [{ text: "End-of-support constant", href: `${ZEBRA}/${h.tag}/zebrad/src/components/sync/end_of_support.rs#L${h.line}` }] };
  }

  function mainnetItem(mainnet, tip) {
    const l = left(mainnet, tip);
    const lines = [`Block ${fmt(mainnet)}, set in ZIP 280 on 13 December 2026. Every node, wallet and signer needs a release that carries this height before then.`];
    if (l && l.blocks > 0) lines.push(`${fmt(l.blocks)} blocks to go from the last reading (about ${fmt(l.hours)} hours at 25 seconds a block).`);
    else if (l) lines.push(`The Mainnet tip (${fmt(tip)}) has reached this height, so NU8 is active on Mainnet.`);
    return { id: "nu8-mainnet", title: "NU8 on Mainnet", status: l && l.blocks <= 0 ? "passed" : "upcoming", lines,
      links: [{ text: "ZIP 280", href: ZIP }, { text: "zcash/zips #1569", href: "https://github.com/zcash/zips/pull/1569" }] };
  }

  // The dates that matter, in order. `chain` is status.json's chain block (tip may be null).
  function deadlines(chain) {
    const tip = chain && chain.tip != null ? chain.tip : null;
    const mainnet = chain && chain.mainnet_height != null ? chain.mainnet_height : null;
    const items = [
      { id: "nu8-testnet", title: "NU8 on Testnet", status: "passed",
        lines: [`Block ${fmt(NU8_TESTNET_HEIGHT)}, active since about 11 December 2026, with branch ID ${NU8_BRANCH_ID}.`,
          "Zebra 8.0.0-rc.1 and Zakura 1.9.2 and later follow it (8.0.0-rc.0 left the chain at block 4,727,361). This board does not read the Testnet tip."],
        links: [{ text: "ZIP 280", href: ZIP }] },
      mainnet == null
        ? { id: "nu8-mainnet", title: "NU8 on Mainnet", status: "not-set",
          lines: ["No Mainnet height yet: ZIP 280 says \"To be determined\" and lists it as an open issue.",
            "Until a height is set, no released wallet or node can be fully ready: each needs a release that carries the height."],
          links: [{ text: "ZIP 280", href: ZIP }, { text: "zcash/zips #1546", href: "https://github.com/zcash/zips/issues/1546" }] }
        : mainnetItem(mainnet, tip),
      ...HALTS.map((h) => haltItem(h, tip)),
    ];
    return items;
  }

  return { NU8_BRANCH_ID, NU8_TESTNET_HEIGHT, NU7_MAINNET_HEIGHT, HALTS, branchName, deadlines };
})();

if (typeof module !== "undefined") module.exports = NU8;

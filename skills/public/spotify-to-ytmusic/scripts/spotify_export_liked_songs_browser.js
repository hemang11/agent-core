(async () => {
  const ROW_SELECTOR = '[data-testid="tracklist-row"], div[role="row"]';
  const WAIT_MS = 1400;
  const MAX_STAGNANT_LOOPS = 20;

  function sleep(ms) {
    return new Promise((resolve) => setTimeout(resolve, ms));
  }

  function normalizeText(value) {
    return (value || "").replace(/\s+/g, " ").trim();
  }

  function parseDurationToSeconds(value) {
    const raw = normalizeText(value);
    if (!raw) return null;
    const parts = raw.split(":").map((part) => Number(part));
    if (parts.some((part) => Number.isNaN(part))) return null;
    let total = 0;
    for (const part of parts) total = total * 60 + part;
    return total;
  }

  function extractTrack(row) {
    const trackLink =
      row.querySelector('a[href*="/track/"]') ||
      row.querySelector('[data-testid="internal-track-link"]');
    const artistLinks = Array.from(row.querySelectorAll('a[href*="/artist/"]'));
    const albumLink = row.querySelector('a[href*="/album/"]');
    const durationNode =
      row.querySelector('[data-testid="track-duration"]') ||
      Array.from(row.querySelectorAll("div, span")).find((node) => /^\d{1,2}:\d{2}$/.test(normalizeText(node.textContent)));

    const title = normalizeText(trackLink?.textContent);
    const artists = artistLinks
      .map((node) => normalizeText(node.textContent))
      .filter(Boolean);
    const album = normalizeText(albumLink?.textContent) || null;
    const duration_seconds = parseDurationToSeconds(durationNode?.textContent);
    const spotify_id = trackLink?.href?.split("/track/")[1]?.split("?")[0] || null;

    if (!title || artists.length === 0) return null;

    return {
      spotify_id,
      title,
      artists,
      album,
      duration_seconds,
    };
  }

  if (!location.hostname.includes("spotify.com")) {
    throw new Error("Open this in Spotify Web Player.");
  }

  if (!location.pathname.includes("/collection/tracks")) {
    console.warn("This works best on https://open.spotify.com/collection/tracks");
  }

  await sleep(1500);

  const initialRow = document.querySelector(ROW_SELECTOR);
  if (!initialRow) {
    throw new Error("No track rows found. Open Liked Songs and make sure the list is visible.");
  }

  const seen = new Map();
  let stagnantLoops = 0;
  let previousCount = 0;

  while (stagnantLoops < MAX_STAGNANT_LOOPS) {
    const rows = Array.from(document.querySelectorAll(ROW_SELECTOR));
    rows.forEach((row) => {
      const track = extractTrack(row);
      if (!track) return;
      const key = track.spotify_id || `${track.title}::${track.artists.join(",")}`;
      if (!seen.has(key)) seen.set(key, track);
    });

    if (seen.size === previousCount) {
      stagnantLoops += 1;
    } else {
      stagnantLoops = 0;
      previousCount = seen.size;
      console.log(`Collected ${seen.size} liked songs so far...`);
    }

    const lastRow = rows[rows.length - 1];
    if (!lastRow) break;

    lastRow.scrollIntoView({ block: "end", behavior: "instant" });
    window.dispatchEvent(new KeyboardEvent("keydown", { key: "PageDown", bubbles: true }));
    window.scrollBy(0, 800);
    await sleep(WAIT_MS);
  }

  const payload = {
    name: "Liked Songs",
    description: "Exported from Spotify Web Player DOM.",
    spotify_url: location.href,
    exported_at: new Date().toISOString(),
    tracks: Array.from(seen.values()),
  };

  const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = `spotify-liked-songs-${Date.now()}.json`;
  anchor.click();
  URL.revokeObjectURL(url);

  console.log(`Exported ${payload.tracks.length} liked songs.`);
})();

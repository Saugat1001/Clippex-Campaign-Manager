/**
 * Normalizes number strings (e.g. "1.2M", "45.3K", "1,234,567", "2.1B") into clean integers.
 */

/**
 * Parse an abbreviated or formatted count into an integer.
 * @param {string|number|null|undefined} raw
 * @returns {number|null}
 */
function parseCount(raw) {
  if (raw === null || raw === undefined) return null;
  if (typeof raw === 'number') {
    return Number.isFinite(raw) ? Math.floor(raw) : null;
  }

  const str = String(raw).trim();
  if (!str) return null;

  // Remove common prefix/suffix words (e.g. "views", "plays", "likes", "comments", "people")
  const cleaned = str
    .replace(/^(views|plays|likes|comments|liked by)\s*:?/i, '')
    .replace(/\s*(views|plays|likes|comments|times|reproductions)$/i, '')
    .trim();

  // Pattern matching: e.g. 1.2M, 45.3K, 3.5B, 800, 1,234,567
  const match = cleaned.match(/([\d.,]+)\s*([kKmMbB])?/);
  if (!match) return null;

  let numPart = match[1];
  const suffix = match[2]?.toUpperCase();

  // Handle European vs Standard comma/dot decimal conventions:
  // If format is like "1,5K" or "1,2M" -> comma is decimal
  // If format is like "1,234,567" -> comma is thousand separator
  if (suffix) {
    numPart = numPart.replace(',', '.');
  } else {
    // If there are multiple commas/dots (e.g. "1,234,567" or "1.234.567")
    if ((numPart.match(/,/g) || []).length > 0 && !numPart.includes('.')) {
      numPart = numPart.replace(/,/g, '');
    } else if ((numPart.match(/\./g) || []).length > 1 && !numPart.includes(',')) {
      numPart = numPart.replace(/\./g, '');
    } else if (numPart.includes(',') && numPart.includes('.')) {
      // E.g. "1,234.56"
      numPart = numPart.replace(/,/g, '');
    }
  }

  const parsedFloat = parseFloat(numPart);
  if (isNaN(parsedFloat)) return null;

  let multiplier = 1;
  if (suffix === 'K') multiplier = 1_000;
  else if (suffix === 'M') multiplier = 1_000_000;
  else if (suffix === 'B') multiplier = 1_000_000_000;

  return Math.round(parsedFloat * multiplier);
}

/**
 * Extracts shortcode from an Instagram URL or ID string
 * e.g. "https://www.instagram.com/reel/C3_a123bcD/" -> "C3_a123bcD"
 * @param {string} urlOrShortcode
 * @returns {string|null}
 */
function extractShortcode(urlOrShortcode) {
  if (!urlOrShortcode) return null;
  const str = String(urlOrShortcode).trim();
  const match = str.match(/(?:reels?|p)\/([A-Za-z0-9_-]+)/i);
  if (match) return match[1];
  // If already pure shortcode
  if (/^[A-Za-z0-9_-]{5,30}$/.test(str)) {
    return str;
  }
  return null;
}

module.exports = {
  parseCount,
  extractShortcode,
};

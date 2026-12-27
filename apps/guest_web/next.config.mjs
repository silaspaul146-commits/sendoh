/** @type {import('next').NextConfig} */
const allowedDevOrigins = (process.env.SENDOH_ALLOWED_DEV_ORIGINS ?? '')
  .split(',')
  .map((origin) => origin.trim())
  .filter(Boolean);

// Everything the site uses is its own: scripts, fonts, images, video.
// Next.js still needs inline scripts and styles for hydration.
const contentSecurityPolicy = [
  "default-src 'self'",
  `script-src 'self' 'unsafe-inline'${process.env.NODE_ENV === 'development' ? " 'unsafe-eval'" : ''}`,
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' data: blob:",
  "font-src 'self' data:",
  "media-src 'self'",
  "connect-src 'self'",
  "object-src 'none'",
  "base-uri 'self'",
  "form-action 'self'",
  // No one can show Sendoh inside their own page and trick taps (click-jacking).
  "frame-ancestors 'none'",
  'upgrade-insecure-requests',
].join('; ');

const securityHeaders = [
  {key: 'Content-Security-Policy', value: contentSecurityPolicy},
  {key: 'Strict-Transport-Security', value: 'max-age=63072000; includeSubDomains'},
  {key: 'X-Frame-Options', value: 'DENY'},
  {key: 'X-Content-Type-Options', value: 'nosniff'},
  {key: 'Referrer-Policy', value: 'strict-origin-when-cross-origin'},
  // The site never needs the camera, microphone or location.
  {key: 'Permissions-Policy', value: 'camera=(), microphone=(), geolocation=(), payment=()'},
];

const config = {
  devIndicators: false,
  poweredByHeader: false,
  async headers() {
    return [{source: '/:path*', headers: securityHeaders}];
  },
  turbopack: {root: process.cwd()},
  ...(allowedDevOrigins.length > 0 ? {allowedDevOrigins} : {}),
};
export default config;

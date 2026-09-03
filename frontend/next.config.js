/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  // Produces a minimal, self-contained `.next/standalone` build (only the
  // files actually needed at runtime, its own tiny `node_modules`) - used
  // by `Dockerfile.production` so the production image doesn't need the
  // full `node_modules`/dev toolchain. Has no effect on `next dev`/local
  // development.
  output: "standalone",
};

module.exports = nextConfig;

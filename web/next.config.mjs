/** @type {import('next').NextConfig} */
const config = {
  output: "export",
  reactStrictMode: true,
  devIndicators: false,
  images: {unoptimized: true},
  experimental: {cpus: 3},
};
export default config;

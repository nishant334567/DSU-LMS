// Next.js config: proxies API calls to the backend and allows PDF uploads and slow quiz requests.

const backendUrl = process.env.BACKEND_URL || "http://127.0.0.1:8000";

const nextConfig = {
  experimental: {
    proxyTimeout: 180_000,
    proxyClientMaxBodySize: 16 * 1024 * 1024,
  },
  /** Send /api/v1 requests to the backend. */
  async rewrites() {
    return [
      {
        source: "/api/v1/:path*",
        destination: `${backendUrl}/api/v1/:path*`,
      },
    ];
  },
};

export default nextConfig;

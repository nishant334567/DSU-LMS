// Root layout: page metadata and global styles.

import "./globals.css";

export const metadata = {
  title: "LENA | Student dashboard",
  description: "Your learning dashboard",
};

/** Wrap every page in the HTML document. */
export default function RootLayout({ children }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}

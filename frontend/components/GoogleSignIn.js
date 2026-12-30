"use client";

// The Google sign-in button.

import Script from "next/script";
import { useEffect, useRef, useState } from "react";

const GOOGLE_CLIENT_ID = process.env.NEXT_PUBLIC_GOOGLE_CLIENT_ID || "";

/** Load Google's script and render its button; onCredential receives the ID token. */
export function GoogleSignIn({ onCredential }) {
  const [ready, setReady] = useState(false);
  const button = useRef(null);

  useEffect(() => {
    if (!ready || !button.current || !window.google?.accounts?.id) return;
    window.google.accounts.id.initialize({
      client_id: GOOGLE_CLIENT_ID,
      callback: ({ credential }) => onCredential(credential),
    });
    button.current.innerHTML = "";
    window.google.accounts.id.renderButton(button.current, {
      theme: "outline",
      size: "large",
      shape: "pill",
      text: "signin_with",
    });
  }, [ready, onCredential]);

  if (!GOOGLE_CLIENT_ID) {
    return <span className="item-meta">Set <code>NEXT_PUBLIC_GOOGLE_CLIENT_ID</code> to enable Google Sign-In</span>;
  }
  return (
    <>
      <Script src="https://accounts.google.com/gsi/client" strategy="afterInteractive" onReady={() => setReady(true)} />
      <div ref={button} />
    </>
  );
}

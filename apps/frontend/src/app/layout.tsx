import type { Metadata } from 'next';

import './globals.css';
import { Providers } from './providers';

export const metadata: Metadata = {
  title: 'FlowForge — Signed Webhooks and Multi-Step Workflows',
  description:
    'FlowForge receives signed webhooks, runs multi-step HTTP workflows on Redis-backed workers, and logs every step with secrets redacted.',
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en" className="dark">
      <body className="font-sans">
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}

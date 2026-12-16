import {ImageResponse} from 'next/og';
import {readFile} from 'node:fs/promises';
import path from 'node:path';

export const runtime = 'nodejs';
export const alt = 'Sendoh: one link for the group, and a list that updates itself.';
export const size = {width: 1200, height: 630};
export const contentType = 'image/png';

/** The card WhatsApp shows with every Sendoh link. Read at thumbnail size, so few and large words. */
export default async function SocialImage() {
  const file = (name: string) => readFile(path.join(process.cwd(), 'public', name));
  const [mark, home] = await Promise.all([file('sendoh-mark.svg'), file('landing/og-home.png')]);
  return new ImageResponse(
    <div style={{display: 'flex', width: '100%', height: '100%', background: '#E3F1EE', color: '#0D3232', fontFamily: 'sans-serif', position: 'relative'}}>
      <div style={{display: 'flex', flexDirection: 'column', justifyContent: 'space-between', width: 720, padding: '64px 0 64px 72px'}}>
        <div style={{display: 'flex', alignItems: 'center', gap: 18}}>
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={`data:image/svg+xml;base64,${mark.toString('base64')}`} alt="" width={44} height={66} />
          <span style={{fontSize: 44, fontWeight: 700, color: '#008080'}}>SENDOH</span>
        </div>
        <div style={{display: 'flex', flexDirection: 'column', fontSize: 78, fontWeight: 700, lineHeight: 1.04, letterSpacing: -3}}>
          <div style={{display: 'flex'}}>Never ask “who</div>
          <div style={{display: 'flex'}}>has paid?” again.</div>
        </div>
        <div style={{display: 'flex', fontSize: 30, color: '#47605F'}}>Organize money. Together.</div>
      </div>
      <div style={{display: 'flex', position: 'absolute', right: 72, top: 60, width: 348, height: 740, padding: 11, borderRadius: 50, background: '#0A1F1F'}}>
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src={`data:image/png;base64,${home.toString('base64')}`} alt="" width={326} height={705} style={{borderRadius: 40}} />
      </div>
    </div>, size,
  );
}

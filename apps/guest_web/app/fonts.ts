import localFont from 'next/font/local';

/* Both fonts are under the SIL Open Font License. They are kept here so a build never depends on Google Fonts. */
const display=localFont({src:'./fonts/bricolage-grotesque.woff2',weight:'200 800',variable:'--lp-display',display:'swap'});
const body=localFont({src:'./fonts/figtree.woff2',weight:'300 900',variable:'--lp-body',display:'swap'});
/** Type for the public pages: the landing page and the demo. */
export const landingFonts=`${display.variable} ${body.variable}`;

import type {Metadata} from 'next';
import {after} from 'next/server';
import './landing.css';
import {Brand, Icon} from './components';
import {LanguageSwitch} from './lang';
import {serverT} from './server-lang';
import {k} from './i18n';
import {founder, supportEmail, supportWhatsApp} from './legal';
import {Phone} from './landing/phone';
import {Journey} from './landing/journey';
import {landingFonts} from './fonts';
import {Film} from './landing/film';
import {androidUrl, demoCollectionUrl} from './landing/links';
import {SANDBOX_PAYER} from './sandbox';

export const metadata: Metadata = {alternates: {canonical: '/'}, robots: {index: true, follow: true}};

/** One collection, start to finish, on the two phones involved. Screens are captures of the app. */
const journey = [
  {screen: 'created', who: k('Mireille, organizer'), title: k('Create it in a minute'), text: k('Name the plan, set the goal and choose what each person gives. Sendoh hands you one link for everyone.'), alt: k('Sendoh app: the collection is created and its link is ready to copy')},
  {screen: 'guest', web: true, who: k('Brenda, friend'), title: k('Friends open the link from WhatsApp'), text: k('Brenda sees who is organizing, how much is raised and what her share is. She has nothing to install.'), alt: k('Sendoh in a browser: the collection total and a Contribute button')},
  {screen: 'review', web: true, who: k('Brenda, friend'), title: k('She sees every cost, then approves'), text: k('The amount, the fees and the total sit on one screen. She confirms with her Mobile Money PIN on her own phone, and Sendoh never sees that PIN.'), alt: k('Sendoh in a browser: contribution, fees and total before approval')},
  {screen: 'people', who: k('Mireille, organizer'), title: k('The list updates itself'), text: k('Paid, pending or not joined yet, next to each name. Money handed over in cash goes on the same list, marked as cash.'), alt: k('Sendoh app: each person with a Paid, Pending or Not joined label')},
  {screen: 'settlement', who: k('Mireille, organizer'), title: k('Check every franc, then close'), text: k('Mireille reviews the total, the fees and what she will receive before closing. Sendoh calls a payout delivered only once MeSomb confirms it.'), alt: k('Sendoh app: the breakdown an organizer checks before closing a collection')},
];

const ways = [
  {screen: 'detail', title: k('In a group'), text: k('One link collects from everyone. You follow it name by name.'), alt: k('Sendoh app: a collection with its total, progress and people')},
  {screen: 'request', title: k('One to one'), text: k('Request and Pay asks for an exact amount, with the reason attached. Direct payments go to a @username.'), alt: k('Sendoh app: a request for 3,000 FCFA with its reason')},
  {screen: 'code', title: k('Face to face'), text: k('With Near2Pay, scan the code of the person beside you. Their name comes up before you pay.'), alt: k('Sendoh app: a personal QR code to get paid nearby')},
];

const trust = [
  [k('A name before a number'), k('You see the person’s name and @username, and confirm it is them, before you pay.')],
  [k('Fees before approval'), k('The amount, the fee and the total are always shown first.')],
  [k('Confirmed and delivered are different'), k('A contribution is confirmed when the money is collected. A payout is delivered when the recipient’s account receives it. Sendoh shows each one only after MeSomb confirms it.')],
  [k('Cash stays cash'), k('Cash is recorded apart from Mobile Money. It carries no fee and is never paid out a second time.')],
  [k('One approval, one payment'), k('If the network drops halfway, Sendoh picks up the same payment instead of starting a new one.')],
];

const moments = [
  [k('Trips and outings'), k('A class excursion or a weekend with friends.')],
  [k('Weddings and celebrations'), k('The dot, the outfits, the reception, the shared gift.')],
  [k('Bereavement and support'), k('Help gathered quickly, with a record the family can rely on.')],
  [k('Class and association dues'), k('The treasurer sees who is up to date without a notebook.')],
  [k('Njangi and tontine'), k('Contributions in rounds, each with its own total and payout.')],
  [k('Everyday paybacks'), k('The taxi, the lunch, the data bundle you covered.')],
];

const story = [
  [k('The gap'), k('Operators solved the transfer. Before it comes the asking and the chasing; after it comes the counting. Those still live in chats, screenshots and notebooks, for every trip, wedding, funeral and class fund.')],
  [k('Why it spreads'), k('A collection is a group activity. One organizer shares one link, and each person who contributes uses Sendoh before ever installing it. The next organizer is already in the group.')],
  [k('How it earns'), k('A small fee when a collection pays out or when money is sent between people, shown before approval. Recording cash is free.')],
  [k('What is built'), k('The Android app, the browser flow for guests and the payment records behind them, in English and French. Contributions are verified in MeSomb’s sandbox. Payouts are built and covered by automated tests; MeSomb has not confirmed a delivery yet.')],
  [k('What comes next'), k('Confirming payout delivery with our payment partner MeSomb, then live Mobile Money and Google Play.')],
];

const faqs = [
  [k('Is Sendoh a wallet?'), k('No. Sendoh keeps no balance for you. Payments run on Mobile Money through our partner MeSomb, and Sendoh organizes who pays what, and why.')],
  [k('Do my friends need the app?'), k('Only the organizer does. Everyone else opens the link in a browser, verifies their number and contributes.')],
  [k('I received a Sendoh link. What do I do?'), k('Open that exact link. It shows the organizer, the purpose and your share before asking you for anything.')],
  [k('Which phones work?'), k('The app runs on Android. On an iPhone or a computer, you can contribute from any Sendoh link in the browser.')],
  [k('Who can use it?'), k('Anyone aged 12 and over. Under 18, you need the permission of a parent or guardian.')],
];

/** Both articles report the BEAC 2024 payment services figures used below. */
const ACCOUNTS_SOURCE = 'https://www.investiraucameroun.com/finance/0405-23354-cemac-le-cameroun-reste-roi-du-mobile-money-en-2024-avec-65-1-des-comptes-et-57-de-la-valeur-des-transactions';
const VOLUME_SOURCE = 'https://www.businessincameroon.com/public-management/0207-16411-wave-targets-cemac-s-largest-mobile-money-market-through-cbc-partnership';

export default async function Home() {
  const {lang, t, money} = await serverT();
  // Wake the server while people read, so the demo opens quickly. The page never waits for it.
  after(async () => {
    const api = process.env.API_INTERNAL_URL;
    if (api) await fetch(`${api}/health`, {cache: 'no-store', signal: AbortSignal.timeout(50000)}).catch(() => {});
  });
  const wa = supportWhatsApp.replace(/[^0-9]/g, '');
  const contact = wa ? `https://wa.me/${wa}` : `mailto:${supportEmail}`;
  /** The quoted question in the headline gets the orange stroke. */
  const headline = t('Never ask “who has paid?” again.').split(/(“[^”]+”|«[^»]+»)/);
  const shot = (name: string) => `/landing/${lang}-${name}.webp`;
  const friends = lang === 'fr' ? ['Junior', 'Kevin'] : ['Nadia', 'Christelle'];
  const n = (value: number) => new Intl.NumberFormat(lang === 'fr' ? 'fr-FR' : 'en').format(value);

  return (
    <div className={`lp ${landingFonts}`}>
      <header className="lp-nav">
        <a href="/" aria-label={t('Sendoh home')}><Brand /></a>
        <nav aria-label={t('Sendoh information')}>
          <a href="#how">{t('How it works')}</a>
          <a href="#film">{t('Demo')}</a>
          <a href="#try">{t('Try it')}</a>
          <a href="#investors">{t('Investors')}</a>
        </nav>
        <div className="lp-nav-end">
          <LanguageSwitch />
          <a className="lp-btn lp-btn-small" href="#app">{t('Get the app')}</a>
        </div>
      </header>

      <main>
        <section className="lp-hero">
          <div className="lp-hero-copy">
            <h1>{headline.map((part, i) => (i % 2 ? <mark key={part}>{part}</mark> : part))}</h1>
            <p className="lp-lead">{t('Sendoh keeps track of money between people in Cameroon. Collect from a whole group with one link, ask a friend to pay you back, or pay the person next to you.')}</p>
            <div className="lp-actions">
              <a className="lp-btn" href="#app">{t('Get the Android app')}</a>
              <a className="lp-btn lp-btn-ghost" href="#film">{t('Watch the film')}</a>
            </div>
            <p className="lp-note">{t('Built for MTN MoMo and Orange Money. Friends can contribute without the app.')}</p>
          </div>
          <div className="lp-hero-art">
            <Phone src={shot('guest')} alt={t('Sendoh in a browser: the collection total and a Contribute button')} web priority className="lp-hero-back" />
            <Phone src={shot('home')} alt={t('Sendoh app home: 7,500 of 25,000 FCFA raised from three contributors')} priority className="lp-hero-front" />
            <p className="lp-bubble" aria-hidden="true"><b>Mireille</b>{t('It’s {amount} each. Pay here, no app needed', {amount: money(2500)})}<u>sendoh.vercel.app</u></p>
          </div>
        </section>

        <section className="lp-problem">
          <div className="lp-wrap lp-problem-grid">
            <div>
              <h2>{t('Mobile Money moves the money. The group chat is left to do the counting.')}</h2>
              <p>{t('Someone always ends up as the accountant: scrolling for screenshots, adding up by hand and reminding people who may have already paid. Sendoh takes over that job.')}</p>
            </div>
            <ul className="lp-chat" aria-label={t('A group chat trying to work out who has paid')}>
              <li className="me">{t('Who has paid for the trip?')}</li>
              <li><b>{friends[0]}</b>{t('I sent mine on Monday, check')}</li>
              <li><b>Ange</b>{t('Sending you the screenshot')}</li>
              <li><b>{friends[1]}</b>{t('I gave {name} cash', {name: friends[0]})}</li>
              <li className="me">{t('So who has NOT paid?')}</li>
            </ul>
          </div>
        </section>

        <section className="lp-section lp-wrap" id="how">
          <div className="lp-heading">
            <h2>{t('One plan, one link, one clear record.')}</h2>
            <p>{t('Follow one collection through the two phones involved. These are screens from the app, with example names and amounts.')}</p>
          </div>
          <Journey steps={journey.map(s => ({who: t(s.who), title: t(s.title), text: t(s.text), alt: t(s.alt), web: s.web, src: shot(s.screen)}))} />
        </section>

        <section className="lp-section lp-tint">
          <div className="lp-wrap">
            <div className="lp-heading">
              <h2>{t('For a group, for one friend, for the person beside you.')}</h2>
            </div>
            <div className="lp-ways">
              {ways.map(w => (
                <article key={w.title}>
                  <h3>{t(w.title)}</h3>
                  <p>{t(w.text)}</p>
                  <div className="lp-crop"><Phone src={shot(w.screen)} alt={t(w.alt)} /></div>
                </article>
              ))}
            </div>
          </div>
        </section>

        <section className="lp-section lp-wrap" id="film">
          <div className="lp-film-head">
            <h2>{t('See it in 80 seconds.')}</h2>
            <p>{t('A group chat, one link, a friend paying from her browser, and a list that updates itself.')} <a href={`/demo?lang=${lang}`}>{t('Open the demo on its own page')}</a></p>
          </div>
          <Film key={lang} lang={lang} />
        </section>

        <section className="lp-section lp-tint">
          <div className="lp-wrap lp-trust">
            <div>
              <h2>{t('When money is shared, the details have to hold.')}</h2>
              <dl>
                {trust.map(([title, text]) => <div key={title}><dt>{t(title)}</dt><dd>{t(text)}</dd></div>)}
              </dl>
            </div>
            <Phone src={shot('send')} alt={t('Sendoh app: who receives, the fees and the total before paying')} />
          </div>
        </section>

        <section className="lp-section lp-wrap">
          <div className="lp-people">
            <h2>{t('Wherever people put money together.')}</h2>
            <img src="/landing/people.webp" alt={t('Three friends using Sendoh together')} width={1200} height={716} loading="lazy" />
          </div>
          <ul className="lp-moments">
            {moments.map(([title, text]) => <li key={title}><h3>{t(title)}</h3><p>{t(text)}</p></li>)}
          </ul>
        </section>

        <section className="lp-invest" id="investors">
          <div className="lp-wrap">
            <div className="lp-heading">
              <h2>{t('Cameroon pays by phone. It still organizes by hand.')}</h2>
              <p>{t('Sendoh is building the layer between the two: the place where people agree on what is owed, see what has been paid, and settle it.')}</p>
            </div>
            <dl className="lp-stats">
              <div><dt>{t('billion FCFA moved through Mobile Money in Cameroon in 2024')}</dt><dd>{n(26773)}</dd></div>
              <div><dt>{t('million Mobile Money accounts at the end of 2024, six million more than a year before')}</dt><dd>{n(30.9)}</dd></div>
              <div><dt>{t('billion Mobile Money transactions in the year')}</dt><dd>{n(2.73)}</dd></div>
            </dl>
            <p className="lp-source">{t('Figures for Cameroon from the BEAC 2024 report on payment services, as reported by')} <a href={ACCOUNTS_SOURCE} target="_blank" rel="noopener">Investir au Cameroun</a> {t('and')} <a href={VOLUME_SOURCE} target="_blank" rel="noopener">Business in Cameroon</a>.</p>
            <dl className="lp-story">
              {story.map(([title, text]) => <div key={title}><dt>{t(title)}</dt><dd>{t(text)}</dd></div>)}
            </dl>
            <div className="lp-founder">
              <p>{t('Sendoh is founded and built in Cameroon by {founder}.', {founder})}</p>
              <div className="lp-contact">
                <a className="lp-btn lp-btn-light" href={contact}>{t('Talk to the founder')}</a>
                <a href={`mailto:${supportEmail}`}>{supportEmail}</a>
              </div>
            </div>
          </div>
        </section>

        <section className="lp-section lp-wrap" id="app">
          <div className="lp-try" id="try">
            <div>
              <h2>{t('Try a sandbox payment')}</h2>
              <p>{t('Sendoh is connected to MeSomb’s sandbox environment. You can explore the payment experience without transferring real money.')}</p>
              <a className="lp-btn" href={demoCollectionUrl}>{t('Open the demo collection')}</a>
            </div>
            <dl>
              <div><dt>{t('Payment method')}</dt><dd>MTN Mobile Money</dd></div>
              <div><dt>{t('Test payment number')}</dt><dd className="lp-number">{SANDBOX_PAYER}</dd></div>
              <div><dt>{t('Real money')}</dt><dd>{t('No real money moves.')}</dd></div>
            </dl>
            <ol>
              <li><b>{t('Sign in')}</b>{t('Use your own phone number. Your code appears on the screen, with no SMS to wait for.')}</li>
              <li><b>{t('Pay')}</b>{t('Enter {number} as the paying number only. MeSomb usually confirms within two minutes.', {number: SANDBOX_PAYER})}</li>
              <li><b>{t('Explore the app')}</b>{t('First add {number} to your Mobile Money numbers in Profile. Then try Request and Pay, a direct payment to @sendoh_demo, or Near2Pay, which is under Send.', {number: SANDBOX_PAYER})}</li>
            </ol>
          </div>
          <div className="lp-get">
            <div>
              <h2>{t('Try Sendoh on your phone.')}</h2>
              <p>{t('The first Android release is ready to explore. Create a collection, invite someone and see both sides.')}</p>
              <a className="lp-btn" href={androidUrl} target="_blank" rel="noopener">{t('Download for Android')}</a>
            </div>
            <div className="lp-qr">
              <img src="/landing/android-qr.svg" alt={t('QR code for the Android download')} width={168} height={168} loading="lazy" />
              <p>{t('On a computer? Scan with your Android phone.')}</p>
            </div>
            <ol>
              <li><b>{t('Download')}</b>{t('The file is on Google Drive. If Drive says it cannot scan the file, choose Download anyway.')}</li>
              <li><b>{t('Allow')}</b>{t('Open the file. Android asks once for permission to install apps from this source.')}</li>
              <li><b>{t('Start')}</b>{t('Sign in with your phone number, choose your name and create your first collection.')}</li>
            </ol>
          </div>
        </section>

        <section className="lp-section lp-wrap lp-faq">
          <h2>{t('Common questions')}</h2>
          <div>{faqs.map(([q, a]) => <details key={q}><summary>{t(q)}</summary><p>{t(a)}</p></details>)}</div>
        </section>
      </main>

      <footer className="lp-footer">
        <div className="lp-wrap">
          <div><Brand /><p>{t('Organize money. Together.')}</p></div>
          <nav aria-label={t('Sendoh information')}>
            <a href="/support">{t('Help')}</a>
            <a href="/privacy">{t('Privacy')}</a>
            <a href="/terms">{t('Terms')}</a>
            <a href="/delete-account">{t('Delete account')}</a>
          </nav>
        </div>
      </footer>
    </div>
  );
}

/** MeSomb's published test number. It only pays; people still sign in with their own number.
 * Set NEXT_PUBLIC_PAYMENTS_LIVE=true when real Mobile Money is switched on, and every hint goes away. */
export const SANDBOX_PAYER='600000001';
export const paymentsLive=process.env.NEXT_PUBLIC_PAYMENTS_LIVE==='true';

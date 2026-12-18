/** Say why admin cannot show anything when cadre does not know the caller. */
export default function NotSignedIn({ detail }: { detail: string }) {
  return (
    <div className="px-4 py-6">
      <h1 className="h3 mb-2">Not signed in</h1>
      <p className="mb-0 text-body-secondary">{detail}</p>
      {process.env.NODE_ENV === 'development' && (
        <p className="mt-2 mb-0 text-body-secondary">
          Run locally, admin signs in with your personal cadre secret, set as
          CADRE_DEV_SECRET.
        </p>
      )}
    </div>
  );
}

import { AlertCircle } from 'lucide-react';

/**
 * Failure notice shown under the contact form when a message was not delivered.
 *
 * The API only reports success when the message was stored and staff were
 * notified, so this renders the reason it failed plus the restaurant's own
 * phone and email, which the visitor can use instead.
 */
export function ContactSubmitError({
  message,
  contactPhone,
  contactEmail,
}: {
  message: string;
  contactPhone?: string;
  contactEmail?: string;
}) {
  return (
    <div
      role="alert"
      className="rounded-lg border border-red-300 bg-red-50 p-4 text-sm text-red-800"
    >
      <p className="flex items-start gap-2 font-medium">
        <AlertCircle className="mt-0.5 h-4 w-4 flex-shrink-0" />
        <span>{message}</span>
      </p>
      {(contactPhone || contactEmail) && (
        <p className="mt-2 pl-6">
          Please contact us directly:{' '}
          {contactPhone && (
            <a
              href={`tel:${contactPhone.replace(/\s+/g, '')}`}
              className="font-semibold underline"
            >
              {contactPhone}
            </a>
          )}
          {contactPhone && contactEmail && ' · '}
          {contactEmail && (
            <a href={`mailto:${contactEmail}`} className="font-semibold underline">
              {contactEmail}
            </a>
          )}
        </p>
      )}
    </div>
  );
}

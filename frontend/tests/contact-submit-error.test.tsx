/**
 * Renders the contact form's failure notice and checks the words and links a
 * visitor actually gets. The API returns these exact messages, so the copy is
 * pinned here: if someone edits the sentence or drops the phone/email
 * fallback, this fails.
 *
 * Run with `npm run test:contact`.
 */
import assert from "node:assert/strict";

import { renderToStaticMarkup } from "react-dom/server";

import { ContactSubmitError } from "../components/contact-submit-error";

const STORAGE_FAILED =
  "We could not save your message, so it has not reached us. Please try again, or contact us directly.";
const NOTIFICATION_FAILED =
  "Your message was saved, but we could not alert our team, so we cannot promise it will be read. Please contact us directly to be sure.";

function render(message: string) {
  return renderToStaticMarkup(
    <ContactSubmitError
      message={message}
      contactPhone="+1 555 0100"
      contactEmail="hello@example.com"
    />
  );
}

// Storage failure: the message never reached us, so say so and offer the
// restaurant's own details.
const storage = render(STORAGE_FAILED);
assert.match(storage, /role="alert"/, "the notice must be announced as an alert");
assert.ok(storage.includes(STORAGE_FAILED), "storage failure copy is missing");
assert.ok(
  storage.includes('href="tel:+15550100"'),
  "storage failure is missing the tap-to-call link"
);
assert.ok(
  storage.includes('href="mailto:hello@example.com"'),
  "storage failure is missing the mailto link"
);
assert.ok(
  storage.includes("+1 555 0100") && storage.includes("hello@example.com"),
  "the phone and email are not shown as text"
);
assert.ok(
  storage.includes("Please contact us directly"),
  "the fallback line is missing"
);

// Notification failure: the message was saved but staff were not told.
const notification = render(NOTIFICATION_FAILED);
assert.ok(notification.includes(NOTIFICATION_FAILED), "notification failure copy is missing");
assert.ok(
  notification.includes('href="tel:+15550100"') &&
    notification.includes('href="mailto:hello@example.com"'),
  "notification failure is missing the contact links"
);

// Neither state may claim the message was sent.
for (const html of [storage, notification]) {
  assert.ok(
    !/Message Sent Successfully/i.test(html),
    "a failure state must never render the success copy"
  );
}

// With no contact details configured the notice still explains the failure.
const bare = renderToStaticMarkup(<ContactSubmitError message={STORAGE_FAILED} />);
assert.ok(bare.includes(STORAGE_FAILED));
assert.ok(!bare.includes("Please contact us directly"), "no fallback line without details");

console.log("contact submit error: failure copy and contact links render");

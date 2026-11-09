# Dynamic sources: filtering customers by subscription

This note is based on a static review of the v5 code. The example has not been tested on a site.

## The example

We want a dynamic mailing list containing the contacts of customers who have an active subscription.

**This cannot currently be configured directly with a Customer source.** A source can only save filters on its own document type. A Customer source therefore cannot save a filter on the status of a related Subscription.

## What is available today

A Subscription source can filter Subscription fields. For example, it can select subscriptions with `status` equal to `Active`, or subscriptions linked to a particular `customer`.

This selects **Subscription records**, not Customer records. Selecting an active subscription does not automatically find the contacts linked to its customer.

There are two ways the source may find an address on a matching Subscription:

- A manually configured source can use its `contact_person` field, which links to the subscription's billing Contact. This depends on the contact being filled in, having an email address, and being accessible to the user running the operation.
- The add-from-filter shortcut uses Dynamic Link discovery. It looks for Contacts linked directly to the Subscription; it does not follow Subscription → Customer → Contact. The reviewed Subscription metadata does not declare `contact_email` as an Email field, so the shortcut cannot be assumed to use it as a fallback.

Preview uses the current user's permissions. Scheduled synchronization uses the source's responsible user's permissions. Actual results depend on the site's data and configuration.

## What would require additional work

To select customers based on their subscriptions, a separate design must define and test:

- What counts as an active subscription, especially when a customer has several subscriptions.
- Which customer contacts should be selected and how duplicate customers or addresses are handled.
- How access to both Customer and Subscription records is checked.
- How preview and synchronization produce consistent results when subscriptions change.

The presence of a filter builder alone does not establish support for filters on related documents.

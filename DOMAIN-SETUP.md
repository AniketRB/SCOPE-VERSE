# Connect myscope.in

The React site, Django API, and `/admin/` run on the same Render service. There is no separate admin deployment.

1. Open **Render → scope-v1-preview → Settings → Custom Domains → Add Custom Domain**. Enter `myscope.in` and save. Render also adds `www.myscope.in` and redirects it to the root domain.
2. Open **GoDaddy → myscope.in → DNS → DNS Records**. Edit the existing website records to these values (do not create duplicate records):

   | Type | Name | Value | TTL |
   | --- | --- | --- | --- |
   | A | @ | 216.24.57.1 | Default |
   | CNAME | www | scope-v1-preview.onrender.com | Default |

   Replace the parked A record and the existing `www` CNAME. Remove conflicting website A/AAAA records for these two names. Keep your nameservers, MX, Brevo verification/DKIM, and DMARC records.
3. In Render's **Environment**, set:

   ```env
   SCOPE_ALLOWED_HOSTS=myscope.in,www.myscope.in
   CSRF_TRUSTED_ORIGINS=https://myscope.in,https://www.myscope.in
   ```

   Save and redeploy. The code also keeps Render's own hostname allowed, so the preview URL continues to work.
4. Return to **Custom Domains** and click **Verify**. Wait for verification and Render's automatic HTTPS certificate. If DNS has not propagated, verify again later.
5. After `https://myscope.in` works over HTTPS, set `SCOPE_PUBLIC_ORIGIN=https://myscope.in` in Render and redeploy. New recovery emails will then link to your domain.
6. Check the landing page, registration, sign-in, and `https://myscope.in/admin/`. Request a fresh password recovery email and confirm its link uses `myscope.in`.

Website DNS and Brevo email authentication are separate. Adding the website records does not authenticate a Brevo sender domain.

References: [Render custom domains](https://render.com/docs/custom-domains), [Render DNS configuration](https://render.com/docs/configure-other-dns).

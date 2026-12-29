# Custom domain

The site can move to a subdomain such as `retail.nayeemuddin.com` without a code change. Do the steps in this order.

1. **Netlify:** Domain management, Add a domain, enter the subdomain, and make it the primary domain.
2. **Hostinger DNS:** add a CNAME record. Name `retail`, target `ecommerce-personalization-radar.netlify.app`. Do not change any existing record.
3. **Netlify:** wait until the domain shows a valid HTTPS certificate.
4. **Netlify:** Deploys, Trigger deploy. The build reads the primary domain, updates every link, the sitemap and the RSS feed, and starts sending the old address to the new one.

Check that `https://retail.nayeemuddin.com/feed.xml` opens and that an old story link lands on the same story.

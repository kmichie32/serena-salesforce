# Salesforce Experience Cloud Patterns

Reference for Salesforce Experience Cloud (formerly Communities) development.

## Site Types: LWR vs. Aura

| Feature | LWR (Lightning Web Runtime) | Aura (Classic) |
|---|---|---|
| Component model | LWC only | Aura + LWC |
| Guest context | No server-side Apex in guest context | Apex callable with proper profile |
| Publish model | Static publish (snapshot) | Dynamic (live Apex) |
| Performance | Faster (static CDN) | Slower |
| Metadata type | ExperienceBundle | ExperienceBundle |
| Recommended for | New sites | Legacy / highly dynamic sites |

**Key rule:** In LWR sites, never call Apex from guest-accessible LWC — it silently fails. Use wire adapters (ConnectApi), platform events, or unauthenticated REST APIs instead.

## Exposing LWC to Experience Builder

To make an LWC component appear in Experience Builder's component palette, add to `js-meta.xml`:

```xml
<LightningComponentBundle>
    <apiVersion>62.0</apiVersion>
    <isExposed>true</isExposed>
    <targets>
        <target>lightningCommunity__Page</target>
        <target>lightningCommunity__Default_Page</target>
    </targets>
    <targetConfigs>
        <targetConfig targets="lightningCommunity__Page">
            <property name="title" type="String" label="Section Title" default="My Title"/>
            <property name="backgroundColor" type="String" label="Background Color" default="#ffffff"/>
        </targetConfig>
    </targetConfigs>
</LightningComponentBundle>
```

## Aura `.design` Files

`.design` files expose Aura component attributes to Experience Builder's property panel:

```xml
<design:component label="My Aura Component">
    <design:attribute name="title" label="Title" description="Displayed heading" required="true"/>
    <design:attribute name="showImage" label="Show Image" description="Toggle banner image"/>
    <design:attribute name="colorScheme" label="Color Scheme"
        datasource="enum://Light,Dark,Auto" default="Light"/>
</design:component>
```

**Rules:**
- Every `@AuraEnabled` property exposed to Experience Builder needs a `<design:attribute>` entry
- `datasource="enum://..."` creates a dropdown in Experience Builder
- Missing `.design` file = component won't surface its properties in the builder

## ExperienceBundle Folder Structure

```
force-app/main/default/
└── experiencebundle/
    └── MySite/                        # Site API name
        ├── config/
        │   └── MySite.json            # Site-level settings (templateType, auth, cache)
        ├── views/
        │   ├── home.json              # Page layout for /home route
        │   ├── product.json           # Page layout for /product/{id} route
        │   └── error404.json          # 404 error page
        └── brandingSets/
            └── MySite_brandingSet.json # Design tokens (colors, fonts)
```

- **config/*.json**: site-level settings (auth type, CDN, guest profile, custom domain)
- **views/*.json**: page layout definitions (component placements, routes, regions)
- **brandingSets/*.json**: CSS design token values (brand colors, font families, sizes)

## Component Targeting Reference

| Target | Description |
|---|---|
| `lightningCommunity__Page` | Appears in any Experience Builder page |
| `lightningCommunity__Default_Page` | Default landing page slot |
| `lightningCommunity__Record_Page` | Record detail pages |
| `lightningCommunity__Record_List` | Record list / filtered list pages |
| `lightningCommunity__Login_Page` | Login / registration pages |

## Aura Component File Types

| Extension | Purpose |
|---|---|
| `.cmp` | Component markup (HTML-like, uses `<aura:component>`) |
| `.design` | Experience Builder property exposure |
| `.app` | Aura application (standalone entry point) |
| `.intf` | Aura interface (contract for `implements=`) |
| `.evt` | Aura event definition (component or application events) |
| `.auradoc` | Documentation markdown for the component |

## Guest User Security Checklist

1. **Never expose Apex methods to guest without `without sharing`** — guest users have no profile record access by default; use `without sharing` and implement explicit object-level checks.
2. **Enable Guest User Site access** in `Setup > Sites > [Site] > Public Access Settings`.
3. **FLS is enforced for guest users** — ensure fields queried in guest context are readable by Guest Profile.
4. **SOQL injection** — always use bind variables (`:variable`) in Apex called from guest context.
5. **Rate limiting** — guest-accessible endpoints hit platform governor limits per site, not per user.

## Deployment Commands

```bash
# Deploy ExperienceBundle metadata
sf project deploy start --metadata ExperienceBundle:MySite

# Retrieve ExperienceBundle from org
sf project retrieve start --metadata ExperienceBundle:MySite

# List available site templates
sf community list template

# Create a new Experience Cloud site
sf community create --name "My Community" --template-name "Build Your Own"

# Publish a site to make changes live
sf community publish --name "My Community"
```

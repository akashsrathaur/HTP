# Provider access review

No HTP appointment, approved requester account, regulated partner mandate, signed provider agreement or authorized provider test credentials were established. All rows are **blocked for live use**. This is a technical readiness inventory. It does not determine legal eligibility.

| Route | Official material reviewed | Evidence still needed |
|---|---|---|
| Aadhaar authentication | [UIDAI requesting agency](https://uidai.gov.in/hi/authentication-requesting-agency) describes the appointment process. | Establish a permitted use and authorized requesting entity arrangement. Confirm current UIDAI rules for consent, authentication method, records and prohibited storage. |
| DigiLocker | [Partner FAQ](https://www.digilocker.gov.in/web/partners/partner-faq) and [API Setu registration](https://api.apisetu.gov.in/) describe requester onboarding and approval. | Approved requester and application, authorized document types, consent exchange, test environment and handling terms. |
| PAN | [Income Tax Department manual](https://www.incometax.gov.in/iec/foportal/help/how-to-verify-bulk-pan-tan) describes an approved external agency bulk service. | Obtain a specific authorized verification service agreement and API specification. A portal workflow grants no API access. |
| Driving licence | [Transport Ministry advisory](https://parivahan.gov.in/sites/default/files/NOTIFICATION%26ADVISORY/08-08-2018.pdf) describes electronic documents for citizens. | This historical advisory does not establish current third-party rights. Confirm an approved requester path and current issuer scope. No scraping. |
| KYC provider | [RBI KYC FAQ](https://www.rbi.org.in/commonman/Upload/English/FAQs/PDFs/KYC09062025.pdf) discusses regulated entity onboarding. | Identify a regulated partner and approved vendor. Verify applicable regulator, permitted delegation, assurance, deletion and incident obligations. |
| CKYCR | [RBI FAQ](https://www.rbi.org.in/commonman/Upload/English/FAQs/PDFs/KYC09062025.pdf) and [registry notice](https://uat.ckycindia.in/ckyc/assets/doc/Download_Consent_Notification.pdf) address customer consent. | Verify eligible reporting entity, explicit purpose-bound consent, current registry rules and evidence retention. No record download. |
| Other issuers | No issuer selected. | Repeat the entire review before adding a route. |

Before implementing any real adapter, confirm current official technical specifications, contractual restrictions, lawful basis, field minimization, revocation, deletion and backup schedules, geographic boundaries, approved test credentials, incident obligations and independent review. No live retention period is assumed. Never submit synthetic fixtures to an external service.

The offline harness exercises HTP's own lifecycle. Its route labels are planning categories only. It accepts no document values, has no transport or production configuration and never issues a wallet credential. Each instance has isolated synthetic grants, revocation and an in-memory event sink. Results are ephemeral. Production credentials and real provider protocols are deliberately absent.

## Synthetic contract matrix

These are fictional HTP test rules only. They do not model the official protocols or determine anyone's eligibility.

| Adapter | Sole purpose | Positive fixture |
|---|---|---|
| Aadhaar | IDENTITY_MATCH | Enabled and matched |
| DigiLocker | ISSUED_DOCUMENT | Issued and unwithdrawn |
| Pan | TAX_STATUS | Active and matched |
| DrivingLicence | DRIVING_PRIVILEGE | Current and unsuspended |
| Kyc | CUSTOMER_REVIEW | Checked with no pending review |
| Ckycr | REGISTRY_CONFIRMATION | Eligible partner fixture and record found |
| OtherIssuer | MEMBERSHIP | Enrolled and uncancelled |

The trusted fixture runner creates one Sandbox for a route and provisions one in-process capability. Only the runner simulates a consent decision. Consumers receive a Client implementing Provider and a single-use grant. No user-submitted consent flag, document, provider token, network transport or production configuration enters this path.

```python
import asyncio
from backend.app.provider_contract import Route
from backend.app.synthetic_adapters import Client, Document, Purpose, Sandbox

async def example():
    box = Sandbox(Route.DIGILOCKER)
    client = Client(box, box.provision())
    grant = box.consent(Purpose.ISSUED_DOCUMENT, Document(True, False), approved=True)
    evidence = await client.verify(grant)
    assert client.valid(evidence)
    client.revoke(grant)
    assert not client.valid(evidence)
    box.disable()

asyncio.run(example())
```

The local clock sets a 60-second deadline from consent through evidence use. Expired entries are pruned on consent and validity checks. Disabling the client clears pending and active references and prevents in-flight success. Events contain categories only and last for the test instance. Release the instance after each run. Credential provenance includes the synthetic source, route, opaque evidence reference and original deadline. Validity requires a live instance match. Evidence cannot be imported into the wallet.

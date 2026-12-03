"""Values that look sensitive but are published for testing or documentation.
Redacting them only costs the user a confusing placeholder."""

# Example credentials from AWS documentation.
AWS_DOC_EXAMPLES = frozenset({"AKIAIOSFODNN7EXAMPLE", "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY"})

# Test card numbers published by payment processors (Stripe, PayPal, Braintree).
TEST_CARDS = frozenset(
    {
        "4242424242424242",
        "4111111111111111",
        "4012888888881881",
        "4000056655665556",
        "5555555555554444",
        "5105105105105100",
        "2223003122003222",
        "378282246310005",
        "371449635398431",
        "6011111111111117",
        "6011000990139424",
        "3056930009020004",
        "36227206271667",
        "3566002020360505",
    }
)

# SSH remotes of public code hosts: shaped like an email, never a person's.
FORGE_REMOTES = ("git@github.com", "git@gitlab.com", "git@bitbucket.org", "git@ssh.dev.azure.com")

# UPI handles. Third-party apps from NPCI's published list (checked Dec 2026),
# plus the handles of banks' own UPI apps. A handle not listed here can still
# match when the text calls it a UPI ID or VPA.
UPI_HANDLES = frozenset(
    {
        "abcdicici", "abfspay", "apl", "axisb", "axl", "fkaxis", "goaxb", "ibl", "icici", "idfcbank",
        "ikwik", "jupiteraxis", "naviaxis", "niyoicici", "okaxis", "okhdfcbank", "okicici", "oksbi",
        "paytm", "pingpay", "ptaxis", "pthdfc", "ptsbi", "ptyes", "rapl", "shriramhdfcbank",
        "sliceaxis", "tapicici", "timecosmos", "waaxis", "wahdfcbank", "waicici", "wasbi", "yapl",
        "ybl", "yesg",
        "upi", "sbi", "hdfcbank", "axisbank", "kotak", "kmbl", "pnb", "barodampay", "unionbank",
        "cnrb", "federal", "indus", "aubank", "yesbank", "idbi", "airtel", "jio", "freecharge", "fbl",
    }
)

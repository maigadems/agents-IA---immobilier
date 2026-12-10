"""Un jeton expire ou revoque relance le consentement au lieu de planter."""

from google.auth.exceptions import RefreshError

from agent.tools import google_auth


class FauxJeton:
    valid, expired, refresh_token = False, True, "r"

    def refresh(self, requete):
        raise RefreshError("invalid_grant: Token has been expired or revoked.")


class NouveauJeton:
    valid = True

    def to_json(self):
        return '{"neuf": true}'


def test_jeton_revoque_redemande_le_consentement(tmp_path, monkeypatch):
    jeton, secrets = tmp_path / "token.json", tmp_path / "credentials.json"
    jeton.write_text("{}", encoding="utf-8")
    secrets.write_text("{}", encoding="utf-8")
    monkeypatch.setenv("GOOGLE_CREDENTIALS_FILE", str(secrets))
    monkeypatch.setattr(google_auth.Credentials, "from_authorized_user_file", lambda *a: FauxJeton())
    consentements = []

    class Flux:
        def run_local_server(self, port):
            consentements.append(port)
            return NouveauJeton()
    monkeypatch.setattr(google_auth.InstalledAppFlow, "from_client_secrets_file", lambda *a: Flux())

    assert isinstance(google_auth.identifiants(fichier_jeton=jeton), NouveauJeton)
    assert consentements == [0] and jeton.read_text(encoding="utf-8") == '{"neuf": true}'

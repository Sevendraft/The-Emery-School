# Portal tab behaviour and session expiry

## Portal links

Public-site entry points for Applicants, Student Portal, College LMS, Parents and Staff open in a separate browser tab. The links use `target="_blank"` together with `rel="noopener noreferrer"`. Normal institutional website navigation remains in the current tab. The Student Portal and LMS cross-links also open the other portal in a new tab so the current portal remains available.

## Inactivity timeout

- Standard authenticated sessions expire after **20 minutes without a request**.
- Selecting **Remember me** extends the inactivity window to **7 days**.
- The timeout is sliding: a successful request from an active session refreshes its inactivity timestamp.
- Expiry is enforced server-side for student, LMS, staff, applicant and parent sessions. The Student Portal and LMS share the same student session and therefore the same expiry.
- When an authenticated user returns after the applicable idle period, the session is cleared and the user is sent to the appropriate sign-in page with an expiry message.
- Browser session cookies remain HTTP-only and SameSite=Lax; production deployments should set `COOKIE_SECURE=1` and serve the site over HTTPS.

The durations can be changed through `SESSION_IDLE_TIMEOUT_SECONDS` and `REMEMBER_ME_SESSION_SECONDS` application configuration values. Defaults are 1200 and 604800 seconds respectively.

School International student accounts use the same server-enforced inactivity policy. Student login is independent of College student credentials and uses its own `school_student_id` session key.

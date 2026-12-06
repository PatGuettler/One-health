// Site settings.
//   contactEmail  where vet practices write to get set up ("Get set up" on /vets/).
//   formEndpoint  free form-to-email service (FormSubmit, no account or keys) that
//                 delivers "Let us email them" requests from /ask/ and setup
//                 requests from /vets/ to contactEmail. The first submission sends
//                 an activation email to that inbox; click it once. Empty turns these off.
//   reportApi     address of our server (python -m onehealth serve) so /report/ can send
//                 FDA reports in the reporter's name. Empty: reporters email the form themselves.
window.OH = {
  contactEmail: "PatGuettler@gmail.com",
  formEndpoint: "https://formsubmit.co/ajax/PatGuettler@gmail.com",
  reportApi: "",
};

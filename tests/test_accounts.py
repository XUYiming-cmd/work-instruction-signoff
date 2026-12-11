from local_http import LocalCase,Client

class AccountTests(LocalCase):
    def test_request_incident_and_separation(self):
        guest=Client()
        admin=self.login("admin")
        lead=self.login("lead")
        req={"kind":"apply","emp":"7830","name":"Test User","role":"operator","line":"A","note":"assembly","password":"MyDemo12345"}
        ticket=self.assert_call(guest,"account/ticket",req)["ref"]
        self.assert_call(guest,"login",{"id":"7830","password":req["password"]},401)
        self.assert_call(lead,"account/resolve",{"ref":ticket,"action":"approve","resolution":"OK"},403)
        self.assert_call(admin,"account/resolve",{"ref":ticket,"action":"approve","resolution":"Checked ID"})
        self.assertEqual(self.assert_call(guest,"account/status",{"ref":ticket,"emp":"7830"})["status"],"approve")
        employee=self.assert_call(guest,"login",{"id":"7830","password":req["password"]})
        self.assertEqual(employee["emp"],"7830")
        ref=self.assert_call(Client(),"account/ticket",req|{"kind":"incident","note":"Disable demo account"})["ref"]
        self.assert_call(admin,"account/resolve",{"ref":ref,"action":"disable","resolution":"Disabled"})
        self.assert_call(guest,"state",status=401)
        self.assert_call(guest,"login",{"id":"7830","password":req["password"]},401)
        self.assert_call(admin,"run/1",status=403)
        self.assert_call(lead,"account/ticket",req,status=409)

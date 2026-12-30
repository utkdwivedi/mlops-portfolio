package main

import (
	"fmt"
	"net/http"
	"net/http/httptest"
	"testing"
)

func TestPredict(t *testing.T) {
	for _, c := range []struct {
		status int
		body   string
		ok     bool
	}{
		{200, `{"model_version":"a","predictions":[{"displacement_m":1,"velocity_m_s":0}]}`, true},
		{200, `{"model_version":"b","predictions":[{"displacement_m":1,"velocity_m_s":0}]}`, false},
		{200, `{"model_version":"a","predictions":[{}]}`, false}, {200, "bad", false}, {503, "{}", false}} {
		srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
			if r.URL.Path != "/predict" || r.Method != "POST" {
				t.Error("bad request")
			}
			w.WriteHeader(c.status)
			fmt.Fprint(w, c.body)
		}))
		_, err := predict(srv.URL, "a")
		srv.Close()
		if (err == nil) != c.ok {
			t.Error(c, err)
		}
	}
}

package main

import (
	"bytes"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"os"
	"time"
)

func predict(url, version string) (string, error) {
	c := http.Client{Timeout: 4 * time.Second}
	r, e := c.Post(url+"/predict", "application/json", bytes.NewBufferString(`{"time_s":1.25,"damping_ratio":0.2,"omega_rad_s":1.4}`))
	if e != nil {
		return "", e
	}
	defer r.Body.Close()
	if r.StatusCode != 200 {
		return "", fmt.Errorf("status %d", r.StatusCode)
	}
	b, e := io.ReadAll(io.LimitReader(r.Body, 8192))
	if e != nil {
		return "", e
	}
	var v struct {
		Version     string `json:"model_version"`
		Predictions []struct {
			X *float64 `json:"displacement_m"`
			V *float64 `json:"velocity_m_s"`
		} `json:"predictions"`
	}
	if e = json.Unmarshal(b, &v); e != nil {
		return "", e
	}
	if v.Version != version || len(v.Predictions) != 1 || v.Predictions[0].X == nil || v.Predictions[0].V == nil {
		return "", fmt.Errorf("unexpected prediction or version")
	}
	return string(b), nil
}
func main() {
	url := "http://127.0.0.1:8000"
	if len(os.Args) > 1 {
		url = os.Args[1]
	}
	data, e := predict(url, "spring-1.0.0")
	if e != nil {
		fmt.Fprintln(os.Stderr, e)
		os.Exit(1)
	}
	fmt.Println(data)
}

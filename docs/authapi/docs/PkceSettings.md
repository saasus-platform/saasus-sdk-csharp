# authapi.Model.PkceSettings
PKCE settings for hosted login.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**PkceRequired** | **bool** | Whether PKCE is required at hosted login entry. Required when updating PKCE settings; defaults to false for unconfigured environments. | 
**PkceStartUrl** | **string** | HTTP(S) URL where the application starts PKCE. Required when updating PKCE settings. An empty string uses callback_url. | 

[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


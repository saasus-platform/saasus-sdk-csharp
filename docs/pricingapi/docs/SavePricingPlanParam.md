# pricingapi.Model.SavePricingPlanParam

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**Name** | **string** | Pricing plan name | 
**DisplayName** | **string** | Pricing plan display name | 
**Description** | **string** | Pricing plan description | 
**MenuIds** | **List&lt;string&gt;** | Menu ID to be added to the pricing plan | 
**MeteringUnitLimits** | [**List&lt;MeteringUnitLimit&gt;**](MeteringUnitLimit.md) | Usage limits independent of billing. On update, omit to preserve, send an empty array to clear, or provide the complete replacement list. | [optional] 

[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)

